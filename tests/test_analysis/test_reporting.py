"""Tests for reproducible analytics report generation."""

from __future__ import annotations

import json

import networkx as nx
import pytest

from traffic_twin.analysis.contracts import AnalysisError
from traffic_twin.analysis.reporting import (
    ANALYTICS_LIMITATIONS,
    ReportingError,
    analyze_all,
    build_analytics_report,
    dumps,
    loads,
    render_markdown,
    report_identity,
    report_metadata,
    write_analytics_report,
)


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    for node in (1, 2, 3):
        graph.add_node(node, x=85.3 + node / 1000, y=27.7 + node / 1000)
    graph.add_edge(1, 2, key=0, osmid=10, highway="primary", length=100.0)
    graph.add_edge(2, 1, key=0, osmid=10, highway="primary", length=100.0)
    graph.add_edge(2, 3, key=0, osmid=11, highway="residential", length=90.0)
    return graph


def _report(**overrides) -> dict:
    values = dict(
        created_utc="2026-12-05T00:00:00.000000Z",
        sections=["connectivity", "topology"],
    )
    values.update(overrides)
    return build_analytics_report(_graph(), **values)


def test_report_contains_only_the_requested_sections() -> None:
    report = _report()
    assert sorted(report["sections"]) == ["connectivity", "topology"]
    assert report["section_order"] == ["connectivity", "topology"]


def test_all_sections_can_be_computed() -> None:
    report = build_analytics_report(
        _graph(), created_utc="2026-12-05T00:00:00.000000Z"
    )
    assert "centrality" in report["sections"]
    assert "access_metadata" in report["sections"]
    assert "control_nodes" in report["sections"]


def test_unknown_section_is_refused_not_skipped() -> None:
    with pytest.raises(ReportingError, match="unknown analysis section"):
        analyze_all(_graph(), sections=["connectivity", "teleportation"])


def test_report_is_deterministic() -> None:
    first = dumps(_report())
    second = dumps(_report())
    assert first == second
    assert json.loads(first)["sections"]["topology"]["status"] in {"OK", "WARNING"}


def test_report_carries_the_standing_limitations() -> None:
    report = _report()
    assert report["limitations"] == list(ANALYTICS_LIMITATIONS)
    assert any("not observed traffic" in item for item in ANALYTICS_LIMITATIONS)


def test_report_identity_binds_the_report_to_its_graph() -> None:
    identity = report_identity(_report())
    assert len(identity["report_fingerprint"]) == 64
    assert len(identity["graph_fingerprint"]) == 64


def test_report_metadata_summarises_section_statuses() -> None:
    metadata = report_metadata(_report())
    assert set(metadata["sections"]) == {"connectivity", "topology"}
    assert metadata["graph"]["node_count"] == 3


def test_markdown_lists_statuses_metrics_and_limitations() -> None:
    markdown = render_markdown(_report())
    assert "# Road network analytics" in markdown
    assert "| connectivity |" in markdown
    assert "## Limitations" in markdown
    assert "not observed traffic" in markdown


def test_markdown_marks_unavailable_values_explicitly() -> None:
    markdown = render_markdown(_report(sections=["control_nodes"]))
    assert "not available" in markdown


def test_write_produces_json_and_markdown_atomically(tmp_path) -> None:
    written = write_analytics_report(_report(), tmp_path)
    assert set(written) == {"json", "markdown"}
    assert json.loads(written["json"].read_text(encoding="utf-8"))["graph"]["node_count"] == 3
    assert sorted(item.name for item in tmp_path.iterdir()) == [
        "network-analytics.json",
        "network-analytics.md",
    ]


def test_write_refuses_to_overwrite_by_default(tmp_path) -> None:
    write_analytics_report(_report(), tmp_path)
    with pytest.raises(ReportingError, match="refusing to overwrite"):
        write_analytics_report(_report(), tmp_path)


def test_write_can_overwrite_when_asked(tmp_path) -> None:
    write_analytics_report(_report(), tmp_path)
    written = write_analytics_report(
        _report(sections=["topology"]), tmp_path, overwrite=True
    )
    payload = json.loads(written["json"].read_text(encoding="utf-8"))
    assert sorted(payload["sections"]) == ["topology"]


def test_json_only_write_skips_markdown(tmp_path) -> None:
    written = write_analytics_report(_report(), tmp_path, markdown=False)
    assert set(written) == {"json"}
    assert [item.name for item in tmp_path.iterdir()] == ["network-analytics.json"]


def test_loads_rejects_malformed_json() -> None:
    with pytest.raises(ReportingError, match="not valid JSON"):
        loads("{nope")


def test_dumps_rejects_an_unknown_schema_version() -> None:
    report = _report()
    report["analysis_schema_version"] = 5
    with pytest.raises(AnalysisError, match="analysis_schema_version"):
        dumps(report)
