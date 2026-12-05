"""Command-line interface for road-network analytics.

The CLI reads an existing GraphML road graph and writes machine-readable analytics.
It never modifies the input and never writes into the input's directory by
default. Exit codes are distinct so a caller can tell a usage error from a refused
overwrite.

Exit codes:
    0  report written
    2  invalid arguments or unreadable graph
    3  report destination already populated, or analytics failed
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from traffic_twin.analysis.contracts import AnalysisError
from traffic_twin.analysis.reporting import (
    DEFAULT_ANALYSERS,
    ReportingError,
    build_analytics_report,
    report_metadata,
    write_analytics_report,
)

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
EXIT_OUTPUT_CONFLICT = 3

#: Exceptions osmnx can raise for a malformed or unreadable GraphML document.
GRAPH_READ_ERRORS = (OSError, ValueError, TypeError, KeyError, ET.ParseError)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="network-analytics",
        description=(
            "Compute road-network analytics for an extracted GraphML graph. "
            "All metrics describe network structure, not observed traffic."
        ),
    )
    parser.add_argument("graph", type=Path, help="path to a GraphML road graph")
    parser.add_argument(
        "--section",
        action="append",
        choices=sorted([*DEFAULT_ANALYSERS, "spatial"]),
        help="section to compute; repeatable (default: all)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="directory for the report (default: alongside the graph, in reports/)",
    )
    parser.add_argument(
        "--stem",
        default="network-analytics",
        help="report file stem (default: network-analytics)",
    )
    parser.add_argument(
        "--no-markdown",
        action="store_true",
        help="write only the JSON report",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an existing report (refused by default)",
    )
    return parser


def _load_graph(path: Path):
    if not path.is_file():
        raise ReportingError(f"graph file not found: {path}")
    import osmnx as ox

    try:
        return ox.load_graphml(path)
    except GRAPH_READ_ERRORS as exc:
        raise ReportingError(f"could not read GraphML at {path}: {exc}") from exc


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)

    try:
        graph = _load_graph(arguments.graph)
    except ReportingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    output_dir = arguments.output_dir or (arguments.graph.parent / "reports")

    try:
        report = build_analytics_report(
            graph,
            created_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            sections=arguments.section,
            configuration={"source_graph": arguments.graph.name},
            software={"interface": "cli"},
        )
    except (AnalysisError, ReportingError) as exc:
        print(f"error: analytics failed: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    try:
        written = write_analytics_report(
            report,
            output_dir,
            stem=arguments.stem,
            markdown=not arguments.no_markdown,
            overwrite=arguments.overwrite,
        )
    except ReportingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_OUTPUT_CONFLICT

    print(json.dumps(report_metadata(report), indent=2, sort_keys=True))
    for kind, path in sorted(written.items()):
        print(f"wrote {kind}: {path}")
    return EXIT_OK


__all__ = [
    "EXIT_INPUT_ERROR",
    "EXIT_OK",
    "EXIT_OUTPUT_CONFLICT",
    "GRAPH_READ_ERRORS",
    "main",
]


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
