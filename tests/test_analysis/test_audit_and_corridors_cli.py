"""End-to-end test of scripts/audit_and_corridors.py on a tmp GraphML."""

import json
from pathlib import Path

import networkx as nx
import pytest

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mini_kathmandu.osm.xml"


@pytest.fixture()
def tiny_graphml(tmp_path):
    import osmnx as ox

    graph = ox.graph_from_xml(FIXTURE, simplify=False)
    target = tmp_path / "mini.graphml"
    nx.write_graphml(graph, target)
    return target


def test_audit_cli_writes_all_artifacts(tiny_graphml, tmp_path):
    import importlib.util
    import sys

    script = Path(__file__).resolve().parents[1].parent / "scripts" / "audit_and_corridors.py"
    spec = importlib.util.spec_from_file_location("audit_and_corridors", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules["audit_and_corridors"] = module
    spec.loader.exec_module(module)

    out_dir = tmp_path / "out"
    rc = module.main(
        ["--graphml", str(tiny_graphml), "--output-dir", str(out_dir), "--top-edges", "4"]
    )
    assert rc == 0
    audit = json.loads((out_dir / "audit_report.json").read_text(encoding="utf-8"))
    assert audit["node_count"] > 0 and audit["edge_count"] > 0
    gap_text = (out_dir / "gap_register.csv").read_text(encoding="utf-8")
    assert "lanes,edge" in gap_text  # fixture way 101 deliberately lacks lanes
    corridors = json.loads((out_dir / "corridors.json").read_text(encoding="utf-8"))
    assert corridors["graph"]["node_count"] == audit["node_count"]
    assert "corridors" in corridors
