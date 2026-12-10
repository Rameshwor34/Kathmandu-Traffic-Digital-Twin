"""Audit an extracted GraphML graph and select L2 corridor candidates (M2-U2).

Usage:
  python scripts/audit_and_corridors.py --graphml <path> --output-dir <dir>
      [--config configs/network/network.yaml] [--sample-size 256]
      [--top-edges 200] [--max-corridors 20]

Writes audit_report.json, gap_register.csv and corridors.json into
--output-dir (create it if needed), and prints a one-line summary per
artifact. Missing tags are documented in the gap register, never imputed.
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


def main(argv: list[str] | None = None) -> int:
    import networkx as nx

    from traffic_twin.analysis.corridors import select_corridor_candidates
    from traffic_twin.config import load_config
    from traffic_twin.extraction.audit import (
        DEFAULT_AUDIT_TAGS,
        audit_graph,
        gap_register_rows,
        write_gap_register,
    )

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphml", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--config", default="configs/network/network.yaml")
    parser.add_argument("--sample-size", type=int, default=256)
    parser.add_argument("--top-edges", type=int, default=200)
    parser.add_argument("--max-corridors", type=int, default=20)
    args = parser.parse_args(argv)

    graph_path = Path(args.graphml)
    if not graph_path.is_file():
        print(f"graphml not found: {graph_path}", file=sys.stderr)
        return 2
    graph = nx.read_graphml(graph_path)
    if not isinstance(graph, nx.MultiDiGraph):
        graph = nx.MultiDiGraph(graph)

    settings: dict = {}
    seed = 42
    try:
        config = load_config(args.config if Path(args.config).is_absolute() else ROOT / args.config)
        settings = config.get("osm_extraction") or {}
        if isinstance(settings.get("seed"), int):
            seed = settings["seed"]
    except Exception as exc:  # config is advisory here; defaults still apply
        print(f"warning: could not read config ({exc}); using defaults", file=sys.stderr)
    audit_tags = settings.get("audit_tags") or list(DEFAULT_AUDIT_TAGS)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    report = audit_graph(graph, tags=tuple(audit_tags))
    audit_path = output_dir / "audit_report.json"
    audit_path.write_text(
        json.dumps({"source_graphml": str(graph_path), **report.as_dict()}, indent=2) + "\n",
        encoding="utf-8",
    )
    rows = gap_register_rows(report)
    gap_path = write_gap_register(rows, output_dir / "gap_register.csv")

    corridors = select_corridor_candidates(
        graph,
        seed=seed,
        sample_size=args.sample_size,
        top_edges=args.top_edges,
        max_corridors=args.max_corridors,
    )
    corridors_path = output_dir / "corridors.json"
    corridors_path.write_text(
        json.dumps({"source_graphml": str(graph_path), **corridors}, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"graph: nodes={graph.number_of_nodes()} directed_edges={graph.number_of_edges()}")
    print(f"audit_report: {audit_path} gaps={len(rows)}")
    print(f"gap_register: {gap_path}")
    print(
        f"corridors: {corridors_path} candidates={len(corridors['corridors'])} "
        f"estimated={corridors['method']['estimated']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
