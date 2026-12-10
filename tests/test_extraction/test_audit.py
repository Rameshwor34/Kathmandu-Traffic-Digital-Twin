"""Tests for the M2-U1 tag audit and gap register (pure functions)."""

from pathlib import Path

import pytest

from traffic_twin.extraction.audit import (
    DEFAULT_AUDIT_TAGS,
    AuditError,
    audit_elements,
    audit_graph,
    gap_register_rows,
    write_gap_register,
)

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"


def _coverage(rows, tag, scope="edge"):
    return next(r for r in rows if r.tag == tag and r.scope == scope)


def test_audit_counts_present_missing_malformed():
    edges = [
        ("1->2", {"lanes": "2", "maxspeed": "50", "oneway": "yes"}),
        ("2->3", {"lanes": "0", "oneway": "maybe"}),
        ("3->4", {}),
    ]
    rows = audit_elements(edges, scope="edge", tags=("lanes", "maxspeed", "oneway"))
    lanes = _coverage(rows, "lanes")
    assert (lanes.total, lanes.present, lanes.missing, lanes.malformed) == (3, 2, 1, 1)
    assert lanes.present_fraction == pytest.approx(2 / 3)
    assert lanes.malformed_fraction == pytest.approx(1 / 3)
    maxspeed = _coverage(rows, "maxspeed")
    assert (maxspeed.present, maxspeed.missing, maxspeed.malformed) == (1, 2, 0)
    oneway = _coverage(rows, "oneway")
    assert (oneway.present, oneway.malformed) == (2, 1)


@pytest.mark.parametrize(
    ("tag", "value", "ok"),
    [
        ("lanes", "2", True),
        ("lanes", 3, True),
        ("lanes", "0", False),
        ("lanes", "two", False),
        ("lanes", True, False),
        ("maxspeed", "50", True),
        ("maxspeed", "30 km/h", True),
        ("maxspeed", "25 mph", True),
        ("maxspeed", "fast", False),
        ("maxspeed", "-10", False),
        ("oneway", "yes", True),
        ("oneway", "-1", True),
        ("oneway", False, True),
        ("oneway", "maybe", False),
        ("width", "3.5", True),
        ("width", "-1", False),
        ("width", "wide", False),
    ],
)
def test_tag_validators(tag, value, ok):
    rows = audit_elements([("e1", {tag: value})], scope="edge", tags=(tag,))
    assert (rows[0].malformed == 0) is ok


def test_empty_scope_fractions_are_zero():
    rows = audit_elements([], scope="node", tags=("lanes",))
    assert rows[0].total == 0
    assert rows[0].present_fraction == 0.0
    assert rows[0].missing_fraction == 0.0


def test_invalid_scope_rejected():
    with pytest.raises(AuditError):
        audit_elements([], scope="way", tags=("lanes",))


def test_examples_capped_sorted_and_deterministic():
    edges = [(f"e{i}", {}) for i in range(9, -1, -1)]
    rows = audit_elements(edges, scope="edge", tags=("lanes",))
    # First 5 encountered (e9..e5 in input order), returned sorted; capped scan.
    assert rows[0].example_ids == ("e5", "e6", "e7", "e8", "e9")


def test_gap_register_rows_and_csv(tmp_path):
    edges = [("1->2", {"lanes": "2"}), ("2->3", {})]
    nodes = [("1", {"highway": "traffic_signals"}), ("2", {})]
    from traffic_twin.extraction.audit import AuditReport

    report = AuditReport(
        node_count=2,
        edge_count=2,
        node_coverage=audit_elements(nodes, scope="node", tags=("highway", "lanes")),
        edge_coverage=audit_elements(edges, scope="edge", tags=("highway", "lanes")),
        tags=("highway", "lanes"),
    )
    rows = gap_register_rows(report)
    # highway missing on node 2 and both edges; lanes missing on both nodes
    # and edge 2->3. Node rows first, then edge rows, in audited tag order.
    assert [(r["scope"], r["tag"]) for r in rows] == [
        ("node", "highway"),
        ("node", "lanes"),
        ("edge", "highway"),
        ("edge", "lanes"),
    ]
    target = write_gap_register(rows, tmp_path / "gaps" / "gap_register.csv")
    text = target.read_text(encoding="utf-8")
    assert text.startswith("tag,scope,total,present,missing,malformed")
    assert "lanes,edge,2,1,1,0" in text
    assert report.as_dict()["gap_count"] == 4


def test_audit_graph_on_synthetic_fixture():
    import osmnx as ox

    graph = ox.graph_from_xml(FIXTURE, simplify=False)
    report = audit_graph(graph, tags=DEFAULT_AUDIT_TAGS)
    assert report.edge_count > 0
    lanes = _coverage(report.edge_coverage, "lanes")
    oneway = _coverage(report.edge_coverage, "oneway")
    highway = _coverage(report.edge_coverage, "highway")
    # Fixture: way 101 deliberately lacks lanes/maxspeed; way 102 carries both.
    assert lanes.present >= 1 and lanes.missing >= 1
    assert oneway.missing == 0
    assert highway.present_fraction == 1.0


def test_default_audit_tags_match_adr():
    assert DEFAULT_AUDIT_TAGS == (
        "lanes", "maxspeed", "oneway", "highway", "junction", "traffic_signals",
        "turn:lanes", "access", "motor_vehicle", "motorcycle", "bridge",
        "tunnel", "width", "surface",
    )
