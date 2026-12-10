"""Tests for the L3 junction inventory and L2 corridor shortlist review."""

import json
from pathlib import Path

import networkx as nx
import pytest

from traffic_twin.analysis.corridors import review_corridor_shortlist
from traffic_twin.analysis.junctions import (
    FLAG_LOW_DEGREE,
    FLAG_MISSING_SIGNALS_KEY,
    classify_junction,
    inventory_junctions,
    write_junctions_csv,
)

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    # Signal hub (no literal traffic_signals key) with 4 arms.
    graph.add_node("S", x=85.31, y=27.70, highway="traffic_signals")
    for leaf in ("A", "B", "C", "D"):
        graph.add_node(leaf, x=85.32, y=27.71)
        graph.add_edge("S", leaf, length=100.0)
        graph.add_edge(leaf, "S", length=100.0)
    # Crossing mid-block node on a 2-arm path; isolated node; dead-end leaf.
    graph.add_node("X", x=85.33, y=27.72, highway="crossing")
    graph.add_edge("A", "X", length=50.0)
    graph.add_edge("X", "A", length=50.0)
    graph.add_edge("X", "B", length=50.0)
    graph.add_edge("B", "X", length=50.0)
    graph.add_node("ISO", x=85.34, y=27.73)
    return graph


def test_classify_thresholds():
    assert classify_junction(is_signal=True, undirected_degree=1) == "signal"
    assert classify_junction(is_signal=False, undirected_degree=0) == "isolated"
    assert classify_junction(is_signal=False, undirected_degree=1) == "dead_end"
    assert classify_junction(is_signal=False, undirected_degree=3) == "standard"
    assert classify_junction(is_signal=False, undirected_degree=4) == "multiway"


def test_inventory_counts_and_flags():
    payload = inventory_junctions(_graph())
    counts = payload["counts"]
    assert counts["total"] == 7
    assert counts["signal"] == 1
    assert counts["signal_missing_signals_key"] == 1
    assert counts["signal_low_degree"] == 0
    assert counts["crossing"] == 1
    assert counts["isolated"] == 1
    assert payload["signal_node_ids"] == ["S"]
    signal_record = payload["junctions"][0]
    assert signal_record["node_id"] == "S"
    assert signal_record["undirected_degree"] == 4
    assert FLAG_MISSING_SIGNALS_KEY in signal_record["flags"]
    crossing_record = next(r for r in payload["junctions"] if r["node_id"] == "X")
    assert crossing_record["junction_class"] == "standard"
    assert "crossing" in crossing_record["flags"]


def test_low_degree_signal_flagged():
    graph = nx.MultiDiGraph()
    graph.add_node("T", x=1.0, y=2.0, highway="traffic_signals", traffic_signals="signal")
    graph.add_node("U", x=1.1, y=2.0)
    graph.add_edge("T", "U", length=10.0)
    payload = inventory_junctions(graph)
    assert payload["counts"]["signal_low_degree"] == 1
    assert payload["counts"]["signal_missing_signals_key"] == 0


def test_csv_roundtrip_shape(tmp_path):
    payload = inventory_junctions(_graph())
    target = write_junctions_csv(payload, tmp_path / "junctions.csv")
    lines = target.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("node_id,x,y,undirected_degree")
    assert len(lines) == 8  # header + 7 nodes
    assert lines[1].startswith("S,85.31,27.7,4,")


def _corridor_payload():
    return {
        "corridors": [
            {"corridor_id": "L2-C001", "total_length_m": 5000.0,
             "edges": [{"u": "S", "v": "A"}, {"u": "A", "v": "B"}]},
            {"corridor_id": "L2-C002", "total_length_m": 300.0,
             "edges": [{"u": "A", "v": "B"}]},
            {"corridor_id": "L2-C003", "total_length_m": 2000.0,
             "edges": [{"u": "C", "v": "D"}]},
        ]
    }


def test_shortlist_review_criteria_and_signal_touch():
    review = review_corridor_shortlist(
        _corridor_payload(), signal_node_ids=["S"], max_shortlisted=5, min_total_length_m=1000.0
    )
    assert [c["corridor_id"] for c in review["shortlisted"]] == ["L2-C001", "L2-C003"]
    assert review["shortlisted"][0]["signal_intersects"] is True
    assert review["shortlisted"][0]["signal_node_ids"] == ["S"]
    assert review["shortlisted"][1]["signal_intersects"] is False
    assert review["deferred"] == [{"corridor_id": "L2-C002", "reason": "below_min_length"}]


def test_shortlist_cap_defers_rest():
    review = review_corridor_shortlist(
        _corridor_payload(), signal_node_ids=[], max_shortlisted=1, min_total_length_m=1000.0
    )
    assert [c["corridor_id"] for c in review["shortlisted"]] == ["L2-C001"]
    assert {"corridor_id": "L2-C003", "reason": "beyond_max_shortlisted"} in review["deferred"]


def test_cli_on_synthetic_fixture(tmp_path):
    import importlib.util
    import sys

    import osmnx as ox

    graph = ox.graph_from_xml(FIXTURE, simplify=False)
    graphml = tmp_path / "mini.graphml"
    nx.write_graphml(graph, graphml)
    corridors = tmp_path / "corridors.json"
    corridors.write_text(
        json.dumps({"corridors": [
            {"corridor_id": "L2-C001", "total_length_m": 5000.0,
             "edges": [{"u": "2", "v": "4"}]}
        ]}),
        encoding="utf-8",
    )
    script = Path(__file__).resolve().parents[1].parent / "scripts" / "junction_inventory.py"
    spec = importlib.util.spec_from_file_location("junction_inventory", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules["junction_inventory"] = module
    spec.loader.exec_module(module)

    out_dir = tmp_path / "out"
    rc = module.main([
        "--graphml", str(graphml), "--output-dir", str(out_dir),
        "--corridors", str(corridors),
    ])
    assert rc == 0
    payload = json.loads((out_dir / "junctions.json").read_text(encoding="utf-8"))
    assert payload["counts"]["signal"] == 1
    # Fixture signal node 4 has a single arm -> low-degree flag expected.
    assert payload["counts"]["signal_low_degree"] == 1
    shortlist = json.loads((out_dir / "shortlist.json").read_text(encoding="utf-8"))
    assert shortlist["shortlisted"][0]["signal_node_ids"] == ["4"]
    assert (out_dir / "junctions.csv").is_file()
