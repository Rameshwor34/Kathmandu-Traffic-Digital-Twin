"""Tests for the M3 validation report (synthetic graphs + CLI e2e)."""

import json
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import LineString

from traffic_twin.analysis.validation import build_validation_report, render_validation_markdown

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"


def _node(graph, node_id, x=None, y=27.70, **tags):
    if x is None:
        x = 85.31 + 0.001 * int(node_id)
    graph.add_node(node_id, x=x, y=y, osmid=str(node_id), **tags)


def _edge(graph, u, v, **tags):
    tags.setdefault("osmid", f"{u}-{v}")
    if u != v:
        upd = graph.nodes[u]
        vnd = graph.nodes[v]
        tags.setdefault("geometry", LineString([(upd["x"], upd["y"]), (vnd["x"], vnd["y"])]))
    graph.add_edge(u, v, **tags)


def test_clean_tiny_graph_passes_or_warns_without_fail():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    for n in (1, 2, 3):
        _node(graph, n)
    _edge(graph, 1, 2, length=100.0, highway="residential", lanes="2", maxspeed="30", oneway="no")
    _edge(graph, 2, 1, length=100.0, highway="residential", lanes="2", maxspeed="30", oneway="no")
    _edge(graph, 2, 3, length=100.0, highway="residential", lanes="2", maxspeed="30", oneway="yes")
    graph.graph["crs"] = "EPSG:4326"
    report = build_validation_report(graph)
    assert report["overall_verdict"] in ("pass", "warn"), report["checks"]["qa_integrity"]
    assert report["checks"]["length_sanity"]["metrics"]["missing_length"] == 0
    assert report["checks"]["oneway_consistency"]["metrics"] == {
        "oneway_edges": 1, "oneway_with_reverse": 0, "inconsistent_fraction": 0.0,
    }


def test_zero_length_and_self_loop_detected():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    _node(graph, 1)
    _node(graph, 2)
    _edge(graph, 1, 1, length=0.0, highway="service")
    _edge(graph, 1, 2, length=50.0, highway="service")
    report = build_validation_report(graph)
    metrics = report["checks"]["length_sanity"]["metrics"]
    assert metrics["zero_or_negative_length"] == 1
    assert metrics["self_loops"] == 1


def test_missing_length_counted():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    _node(graph, 1)
    _node(graph, 2)
    _edge(graph, 1, 2, highway="service")  # no length attribute
    report = build_validation_report(graph)
    assert report["checks"]["length_sanity"]["metrics"]["missing_length"] == 1
    assert report["checks"]["length_sanity"]["verdict"] == "warn"


def test_oneway_with_reverse_flagged():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    _node(graph, 1)
    _node(graph, 2)
    _edge(graph, 1, 2, length=10.0, highway="residential", oneway="yes", lanes="1", maxspeed="30")
    _edge(graph, 2, 1, length=10.0, highway="residential", oneway="yes", lanes="1", maxspeed="30")
    report = build_validation_report(graph)
    metrics = report["checks"]["oneway_consistency"]["metrics"]
    assert metrics["oneway_with_reverse"] == 2
    assert metrics["inconsistent_fraction"] == 1.0
    assert report["checks"]["oneway_consistency"]["verdict"] == "warn"


def test_disconnected_graph_component_verdict():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    for n in (1, 2, 3, 4):
        _node(graph, n)
    _edge(graph, 1, 2, length=10.0, highway="residential")
    _edge(graph, 3, 4, length=10.0, highway="residential")
    report = build_validation_report(graph)
    assert report["checks"]["connectivity"]["metrics"]["largest_weak_fraction"] == 0.5
    assert report["checks"]["connectivity"]["verdict"] == "fail"
    assert report["overall_verdict"] == "fail"


def test_coverage_by_highway_class():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    for n in (1, 2, 3):
        _node(graph, n)
    _edge(graph, 1, 2, length=10.0, highway="primary", lanes="2", maxspeed="50")
    _edge(graph, 2, 3, length=10.0, highway="residential")
    report = build_validation_report(graph)
    by_class = report["checks"]["attribute_coverage"]["by_highway_class"]
    assert by_class["primary"]["lanes_fraction"] == 1.0
    assert by_class["residential"]["maxspeed_fraction"] == 0.0


def test_markdown_rendering():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    _node(graph, 1)
    _node(graph, 2)
    _edge(graph, 1, 2, length=10.0, highway="service")
    text = render_validation_markdown(build_validation_report(graph))
    assert "# M3 road-network validation report" in text
    assert "| length_sanity |" in text


def test_qa_summary_reads_errors_and_warnings_lists():
    # Regression (M3): network.qa returns errors/warnings lists; reading a
    # nonexistent 'issues' key silently reported zero QA problems.
    from traffic_twin.analysis.validation import _summarize_qa

    payload = {
        "schema_version": 1,
        "validation_status": "FAIL",
        "errors": [{"severity": "ERROR", "code": "invalid_edge_geometries",
                    "feature_ids": ["e1", "e2"], "affected_count": 58}],
        "warnings": [{"severity": "WARNING", "code": "self_loops",
                      "feature_ids": ["e1"], "affected_count": 58}],
    }
    summary = _summarize_qa(payload)
    assert summary["validation_status"] == "FAIL"
    assert summary["error_count"] == 1
    assert summary["warning_count"] == 1
    assert summary["by_code"] == {"invalid_edge_geometries": 1, "self_loops": 1}
    assert summary["example_feature_ids"]["invalid_edge_geometries"] == ["e1", "e2"]


def test_cli_e2e_on_fixture(tmp_path):
    import importlib.util
    import sys

    import osmnx as ox

    graph = ox.graph_from_xml(FIXTURE, simplify=False)
    graphml = tmp_path / "mini.graphml"
    nx.write_graphml(graph, graphml)
    script = Path(__file__).resolve().parents[1].parent / "scripts" / "validate_network.py"
    spec = importlib.util.spec_from_file_location("validate_network", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules["validate_network"] = module
    spec.loader.exec_module(module)

    out_dir = tmp_path / "out"
    rc = module.main(["--graphml", str(graphml), "--output-dir", str(out_dir)])
    assert rc in (0, 1)  # 1 only if a check legitimately fails on the fixture
    report = json.loads((out_dir / "validation_report.json").read_text(encoding="utf-8"))
    assert report["graph"]["node_count"] == 4
    assert report["checks"]["signals"]["counts"]["signal"] == 1
    assert (out_dir / "validation_report.md").is_file()
