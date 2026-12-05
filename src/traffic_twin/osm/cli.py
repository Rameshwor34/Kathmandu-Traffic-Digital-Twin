"""Command-line orchestration for OSM preflight and optional graph QA."""

from __future__ import annotations

import argparse
import hashlib
import json
import stat
import sys
from pathlib import Path
from typing import Sequence
from uuid import uuid4

import geopandas as gpd
import osmnx as ox

from traffic_twin.config import PROJECT_ROOT, load_config
from traffic_twin.network.qa import analyze_road_graph
from traffic_twin.osm.preflight import (
    run_extraction_preflight,
    write_readiness_reports,
)


def _read_study_area(
    boundary_path: Path,
) -> tuple[object, object, object, bool]:
    config = load_config(
        PROJECT_ROOT / "configs/network/network.yaml",
        project_root=PROJECT_ROOT,
    )
    boundary_config = config["study_area"]["boundary"]
    if not boundary_path.is_absolute():
        boundary_path = PROJECT_ROOT / boundary_path
    was_symlink = boundary_path.is_symlink()
    resolved_path = boundary_path.resolve(strict=False)
    if was_symlink or not resolved_path.is_file():
        raise ValueError("study-area boundary must be a regular, non-symlink file")

    frame = gpd.read_file(resolved_path)
    selected = frame
    for key, expected_value in boundary_config.get("feature_filter", {}).items():
        if key not in selected.columns:
            selected = selected.iloc[0:0]
            break
        selected = selected[selected[key] == expected_value]
    if len(selected) != 1:
        raise ValueError(
            "study-area boundary must contain exactly one configured municipal feature"
        )
    if frame.crs is None:
        raise ValueError("study-area boundary has no declared CRS")
    return (
        selected.geometry.iloc[0],
        frame.crs,
        config["coordinate_reference_systems"]["geographic"],
        bool(config["osm_extraction"]["truncate_by_edge"]),
    )


def _load_graph(path: Path):
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    was_symlink = path.is_symlink()
    resolved_path = path.resolve(strict=False)
    try:
        file_stat = resolved_path.lstat()
    except OSError as exc:
        raise ValueError(f"GraphML input is unavailable: {exc}") from exc
    if was_symlink or not stat.S_ISREG(file_stat.st_mode):
        raise ValueError("GraphML input must be a regular, non-symlink file")
    graph_digest = hashlib.sha256()
    with resolved_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            graph_digest.update(chunk)
    before_digest = graph_digest.hexdigest()
    graph = ox.load_graphml(filepath=resolved_path)
    graph_digest = hashlib.sha256()
    with resolved_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            graph_digest.update(chunk)
    after_digest = graph_digest.hexdigest()
    if before_digest != after_digest:
        raise ValueError("GraphML input changed while graph QA was running")
    return graph, file_stat.st_size, after_digest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Validate pinned OSM inputs and optionally QA an existing GraphML "
            "without running extraction."
        )
    )
    parser.add_argument("--pbf", type=Path, required=True)
    parser.add_argument("--boundary", type=Path, required=True)
    parser.add_argument("--expected-pbf-md5", required=True)
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="New, non-existent extraction destination checked for safety only.",
    )
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=PROJECT_ROOT / "reports/osm-readiness",
    )
    parser.add_argument(
        "--graphml",
        type=Path,
        help="Optional existing GraphML file to validate; extraction is never run.",
    )
    parser.add_argument("--minimum-free-bytes", type=int)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run metadata preflight and optional QA, then write JSON and Markdown."""
    args = _parser().parse_args(argv)
    run_id = uuid4().hex
    report = run_extraction_preflight(
        pbf_path=args.pbf,
        boundary_path=args.boundary,
        output_dir=args.output_dir,
        expected_pbf_md5=args.expected_pbf_md5,
        project_root=PROJECT_ROOT,
        minimum_free_bytes=args.minimum_free_bytes,
        run_id=run_id,
    )

    if args.graphml is not None:
        study_area, boundary_crs, expected_crs, truncate_by_edge = (
            _read_study_area(args.boundary)
        )
        graph, graphml_size, graphml_sha256 = _load_graph(args.graphml)
        result = analyze_road_graph(
            graph,
            study_area=study_area,
            study_area_crs=boundary_crs,
            expected_crs=expected_crs,
            truncate_by_edge=truncate_by_edge,
        )
        report["graph_qa"] = {
            "status": result["validation_status"],
            "input_file": args.graphml.name,
            "input_size_bytes": graphml_size,
            "input_sha256": graphml_sha256,
            "results": result,
        }
        operations = report.setdefault("operations", {})
        operations["graph_qa_executed"] = True

    report_directory = args.reports_dir
    if not report_directory.is_absolute():
        report_directory = PROJECT_ROOT / report_directory
    json_path, markdown_path = write_readiness_reports(
        report,
        json_path=report_directory / f"{run_id}.json",
        markdown_path=report_directory / f"{run_id}.md",
    )
    print(
        json.dumps(
            {
                "run_id": run_id,
                "operations": report.get("operations"),
                "preflight_status": report["preflight"]["status"],
                "extraction_status": report["extraction"]["status"],
                "graph_qa_status": report["graph_qa"]["status"],
                "validation_status": report["validation_status"],
                "json_report": str(json_path),
                "markdown_report": str(markdown_path),
            },
            indent=2,
            sort_keys=True,
        )
    )
    if report["preflight"]["status"] == "FAIL":
        return 2
    if report["graph_qa"]["status"] == "FAIL":
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
