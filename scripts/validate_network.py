"""M3 validation report CLI for an extracted GraphML graph.

Usage:
  python scripts/validate_network.py --graphml <path> --output-dir <dir>
      [--config configs/network/network.yaml] [--buffer-metres N]

Writes validation_report.json and validation_report.md. The study area is
the configured AOI boundary buffered (in EPSG:32645) by buffer_metres
(overridable). Exit 0 when no check fails, 1 when any check verdict is
'fail', 2 when inputs cannot be loaded.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _buffered_study_area(config: dict, buffer_metres: float):
    """AOI polygon buffered in EPSG:32645, returned in EPSG:4326 (or None)."""
    from shapely import transform as shapely_transform

    from traffic_twin.config import resolve_project_path
    from traffic_twin.extraction.boundary import prepare_boundary

    boundary = ((config.get("study_area") or {}).get("boundary") or {})
    path = boundary.get("path")
    if not path:
        return None
    geometry, _validation = prepare_boundary(
        resolve_project_path(str(path), ROOT),
        feature_filter=boundary.get("feature_filter") or {},
        source_crs=str(boundary.get("geometry_crs") or "EPSG:4326"),
        metric_crs="EPSG:32645",
    )
    from pyproj import Transformer

    to_metric = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    to_geo = Transformer.from_crs("EPSG:32645", "EPSG:4326", always_xy=True).transform
    projected = shapely_transform(geometry, to_metric, interleaved=False)
    buffered = shapely_transform(projected.buffer(buffer_metres), to_geo, interleaved=False)
    return buffered


def main(argv: list[str] | None = None) -> int:
    import networkx as nx

    from traffic_twin.analysis.validation import build_validation_report, render_validation_markdown
    from traffic_twin.config import load_config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphml", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--config", default="configs/network/network.yaml")
    parser.add_argument("--buffer-metres", type=float, default=None)
    args = parser.parse_args(argv)

    graph_path = Path(args.graphml)
    if not graph_path.is_file():
        print(f"graphml not found: {graph_path}", file=sys.stderr)
        return 2
    graph = nx.read_graphml(graph_path)
    if not isinstance(graph, nx.MultiDiGraph):
        graph = nx.MultiDiGraph(graph)

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    config = load_config(config_path)
    settings = config.get("osm_extraction") or {}
    buffer_metres = args.buffer_metres
    if buffer_metres is None:
        raw = settings.get("buffer_metres", 500)
        buffer_metres = float(raw) if isinstance(raw, (int, float)) else 500.0

    try:
        study_area = _buffered_study_area(config, buffer_metres)
    except Exception as exc:  # boundary optional for QA; report proceeds without it
        print(f"warning: study area unavailable ({exc}); QA runs without polygon", file=sys.stderr)
        study_area = None

    report = build_validation_report(graph, study_area=study_area)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "validation_report.json"
    json_path.write_text(
        json.dumps({"source_graphml": str(graph_path), **report}, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path = output_dir / "validation_report.md"
    md_path.write_text(render_validation_markdown(report), encoding="utf-8")

    print(f"overall_verdict: {report['overall_verdict']}")
    for name, check in report["checks"].items():
        print(f"  {name}: {check['verdict']}")
    print(f"validation_report: {json_path}")
    print(f"validation_report_md: {md_path}")
    return 1 if report["overall_verdict"] == "fail" else 0


if __name__ == "__main__":
    raise SystemExit(main())
