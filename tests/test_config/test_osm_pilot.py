import networkx as nx
import pytest

import scripts.extract_osm_pilot as pilot
from scripts.extract_osm_pilot import (
    PilotExtractionError,
    _graph_summary,
    _select_pilot_polygon,
    _verify_snapshot,
)


def _feature(name, district="KATHMANDU"):
    return {
        "type": "Feature",
        "properties": {"DISTRICT": district, "GaPa_NaPa": name},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[85.30, 27.65], [85.31, 27.65], [85.31, 27.66], [85.30, 27.66], [85.30, 27.65]]],
        },
    }


def test_selects_only_kathmandu_municipality_in_correct_district():
    polygon = _select_pilot_polygon(
        {"features": [_feature("Kathmandu", "LALITPUR"), _feature("Kathmandu")]}
    )
    assert polygon.is_valid
    assert not polygon.is_empty


def test_boundary_loader_rejects_checksum_mismatch(tmp_path, monkeypatch):
    path = tmp_path / "boundary.geojson"
    path.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    monkeypatch.setattr(pilot, "BOUNDARY_SHA256", "incorrect-pin")

    with pytest.raises(PilotExtractionError, match="checksum mismatch"):
        pilot._load_pilot_polygon(path)


def test_snapshot_loader_rejects_md5_mismatch(tmp_path, monkeypatch):
    snapshot = tmp_path / "nepal-latest.osm.pbf"
    snapshot.write_bytes(b"not-a-real-pbf")
    monkeypatch.setattr(pilot, "PBF_MD5", "00000000000000000000000000000000")

    with pytest.raises(PilotExtractionError, match="snapshot PBF MD5 mismatch"):
        _verify_snapshot(snapshot)


@pytest.mark.parametrize("features", [[], [_feature("Kathmandu"), _feature("Kathmandu")]])
def test_rejects_missing_or_ambiguous_municipality(features):
    with pytest.raises(PilotExtractionError, match="expected one Kathmandu municipality"):
        _select_pilot_polygon({"features": features})


def test_graph_summary_reports_topology_and_source_tag_coverage():
    graph = nx.MultiDiGraph()
    graph.add_node(1, highway="traffic_signals")
    graph.add_node(2)
    graph.add_edge(1, 2, length=1000, maxspeed="30", lanes="2")
    graph.add_edge(2, 1, length=1000)

    result = _graph_summary(graph)
    assert result["node_count"] == 2
    assert result["directed_edge_count"] == 2
    assert result["weak_component_count"] == 1
    assert result["largest_weak_component_fraction"] == 1
    assert result["edge_length_km_sum_directed"] == 2
    assert result["edges_with_maxspeed_tag"] == 1
    assert result["edges_with_lanes_tag"] == 1
    assert result["traffic_signal_node_count"] == 1
