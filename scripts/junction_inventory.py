"""L3 junction inventory + L2 corridor shortlist review (M2-U3).

Usage:
  python scripts/junction_inventory.py --graphml <path> --output-dir <dir>
      [--corridors <corridors.json>] [--max-shortlisted 5]
      [--min-length-m 1000]

Writes junctions.json, junctions.csv and (when --corridors is given)
shortlist.json into --output-dir. Signal detection keys on
highway=traffic_signals; gaps are flagged, never imputed.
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

    from traffic_twin.analysis.corridors import review_corridor_shortlist
    from traffic_twin.analysis.junctions import inventory_junctions, write_junctions_csv

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graphml", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--corridors", default=None)
    parser.add_argument("--max-shortlisted", type=int, default=5)
    parser.add_argument("--min-length-m", type=float, default=1000.0)
    args = parser.parse_args(argv)

    graph_path = Path(args.graphml)
    if not graph_path.is_file():
        print(f"graphml not found: {graph_path}", file=sys.stderr)
        return 2
    graph = nx.read_graphml(graph_path)
    if not isinstance(graph, nx.MultiDiGraph):
        graph = nx.MultiDiGraph(graph)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    payload = inventory_junctions(graph)
    json_path = output_dir / "junctions.json"
    json_path.write_text(
        json.dumps({"source_graphml": str(graph_path), **payload}, indent=2) + "\n",
        encoding="utf-8",
    )
    csv_path = write_junctions_csv(payload, output_dir / "junctions.csv")
    counts = payload["counts"]
    print(f"junctions: {json_path} total={counts['total']} signal={counts['signal']} "
          f"dead_end={counts['dead_end']} isolated={counts['isolated']}")
    print(f"junctions_csv: {csv_path}")

    if args.corridors:
        corridors_path = Path(args.corridors)
        if not corridors_path.is_file():
            print(f"corridors not found: {corridors_path}", file=sys.stderr)
            return 2
        corridors_payload = json.loads(corridors_path.read_text(encoding="utf-8"))
        review = review_corridor_shortlist(
            corridors_payload,
            signal_node_ids=payload["signal_node_ids"],
            max_shortlisted=args.max_shortlisted,
            min_total_length_m=args.min_length_m,
        )
        shortlist_path = output_dir / "shortlist.json"
        shortlist_path.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
        print(f"shortlist: {shortlist_path} shortlisted={len(review['shortlisted'])} "
              f"deferred={len(review['deferred'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
