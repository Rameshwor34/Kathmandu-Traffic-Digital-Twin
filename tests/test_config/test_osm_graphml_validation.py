import networkx as nx
import osmnx as ox
import pytest
from shapely.geometry import LineString

from scripts.extract_osm_pilot import (
    POLICY_GRAPH_TAGS,
    PilotExtractionError,
    _validate_graphml_roundtrip,
)


def _policy_graph():
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "EPSG:4326"
    graph.add_node("1001", x=85.3000001, y=27.7000001)
    graph.add_node(
        "1002",
        **{
            "x": 85.3010001,
            "y": 27.7000001,
            "highway": "traffic_signals",
            "junction": "yes",
            "traffic_signals": "signal",
            "traffic_signals:direction": "forward",
            "crossing": "traffic_signals",
            "name": "Synthetic Signal",
            "name:ne": "synthetic",
            "public_transport": "stop_position",
            "designation": "synthetic_designation",
        },
    )

    annotations = {
        "traffic_twin_policy_id": "kathmandu_mixed_motor_vehicle_v1",
        "traffic_twin_included_in_general_road_graph": "true",
        "traffic_twin_is_area_feature": "false",
        "traffic_twin_effective_access_key": "motor_vehicle",
        "traffic_twin_effective_access_value": "private",
        "traffic_twin_effective_access_status": "restricted",
        "traffic_twin_routing_access_status": "restricted_access",
        "traffic_twin_routing_scope": "general_road_candidate",
        "traffic_twin_vehicle_specific_access_json": (
            '{"goods":{"value":"no","status":"restricted"}}'
        ),
        "traffic_twin_conditional_access_json": (
            '{"motor_vehicle:conditional":"no @ (Mo-Fr 08:00-17:00)"}'
        ),
    }
    graph.add_edge(
        "1001",
        "1002",
        key=0,
        osmid=55001,
        highway="residential",
        length=100.25,
        access="private",
        motor_vehicle="private",
        lanes="2",
        maxspeed="30",
        geometry=LineString(
            [(85.3000001, 27.7000001), (85.3010001, 27.7000001)]
        ),
        **annotations,
    )
    assert set(annotations) == set(POLICY_GRAPH_TAGS)
    return graph


def _roundtrip(graph, tmp_path):
    path = tmp_path / "synthetic.graphml"
    ox.save_graphml(graph, filepath=path)
    return ox.load_graphml(path)


def _settings():
    return {
        "preserve_access_tags": [
            "access",
            "motor_vehicle",
            "goods",
        ]
    }


def _single_edge(graph):
    return next(iter(graph.edges(keys=True)))


def test_graphml_roundtrip_preserves_required_semantics(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)

    _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_changed_node_ids(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    node_id = next(iter(reloaded.nodes))
    reloaded = nx.relabel_nodes(
        reloaded,
        {node_id: f"changed-{node_id}"},
        copy=True,
    )

    with pytest.raises(PilotExtractionError, match="changed node IDs"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_changed_directed_edge_identity(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    data = reloaded.get_edge_data(u, v, key)
    reloaded.remove_edge(u, v, key)
    reloaded.add_edge(v, u, key=key, **data)

    with pytest.raises(
        PilotExtractionError,
        match="directed edge identities or keys",
    ):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_changed_multigraph_key(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    data = reloaded.get_edge_data(u, v, key)
    reloaded.remove_edge(u, v, key)
    reloaded.add_edge(u, v, key="different-key", **data)

    with pytest.raises(
        PilotExtractionError,
        match="directed edge identities or keys",
    ):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


@pytest.mark.parametrize(
    ("attribute", "replacement"),
    [
        ("traffic_twin_effective_access_status", "allowed"),
        ("traffic_twin_conditional_access_json", "{}"),
        ("access", "yes"),
        ("lanes", "3"),
        ("maxspeed", "50"),
    ],
)
def test_graphml_roundtrip_rejects_changed_road_attributes(
    tmp_path,
    attribute,
    replacement,
):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    reloaded[u][v][key][attribute] = replacement

    with pytest.raises(PilotExtractionError, match=attribute):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_lost_signal_node(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    signal_node = next(
        node_id
        for node_id, data in reloaded.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    )
    del reloaded.nodes[signal_node]["highway"]

    with pytest.raises(PilotExtractionError, match="traffic-signal node IDs"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_changed_geometry(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    reloaded[u][v][key]["geometry"] = LineString(
        [(85.3000, 27.7000), (85.3015, 27.7000)]
    )

    with pytest.raises(PilotExtractionError, match="geometry"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_malformed_geometry(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    reloaded[u][v][key]["geometry"] = "not-well-known-text"

    with pytest.raises(PilotExtractionError, match="malformed geometry"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_changed_highway_classification(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    reloaded[u][v][key]["highway"] = "service"

    with pytest.raises(PilotExtractionError, match="highway"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_deleted_edge_geometry(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    del reloaded[u][v][key]["geometry"]

    with pytest.raises(PilotExtractionError, match="removed edge .* geometry"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


@pytest.mark.parametrize("attribute", ["lanes", "maxspeed"])
def test_graphml_roundtrip_rejects_deleted_optional_road_attributes(
    tmp_path,
    attribute,
):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    del reloaded[u][v][key][attribute]

    with pytest.raises(PilotExtractionError, match=attribute):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_removed_edge(tmp_path):
    graph = _policy_graph()
    edge_data = dict(graph["1001"]["1002"][0])
    graph.add_edge("1002", "1001", key=0, **edge_data)
    reloaded = _roundtrip(graph, tmp_path)
    identity = next(
        edge
        for edge in reloaded.edges(keys=True)
        if str(edge[0]) == "1002"
    )
    reloaded.remove_edge(*identity)

    with pytest.raises(
        PilotExtractionError,
        match="directed edge identities or keys",
    ):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_removed_edge_and_duplicate_replacement(
    tmp_path,
):
    graph = _policy_graph()
    edge_data = dict(graph["1001"]["1002"][0])
    graph.add_edge("1001", "1002", key=1, **edge_data)
    reloaded = _roundtrip(graph, tmp_path)
    source_edge = _single_edge(reloaded)
    duplicate_edge = next(
        edge
        for edge in reloaded.edges(keys=True)
        if edge[:2] == source_edge[:2] and str(edge[2]) != str(source_edge[2])
    )
    reloaded.remove_edge(*duplicate_edge)
    reloaded.add_edge(
        source_edge[0],
        source_edge[1],
        key="duplicate",
        **edge_data,
    )

    with pytest.raises(
        PilotExtractionError,
        match="directed edge identities or keys",
    ):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_missing_required_node_coordinates(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    node_id = next(iter(reloaded.nodes))
    del reloaded.nodes[node_id]["x"]

    with pytest.raises(PilotExtractionError, match="missing valid x"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_missing_required_policy_attribute():
    graph = _policy_graph()
    del graph["1001"]["1002"][0]["traffic_twin_policy_id"]

    with pytest.raises(PilotExtractionError, match="traffic_twin_policy_id"):
        _validate_graphml_roundtrip(graph, graph.copy(), _settings())


def test_graphml_roundtrip_rejects_changed_signal_classification(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    signal_node = next(
        node_id
        for node_id, data in reloaded.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    )
    reloaded.nodes[signal_node]["highway"] = "crossing"

    with pytest.raises(PilotExtractionError, match="traffic-signal node IDs"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())


def test_graphml_roundtrip_rejects_changed_access_restriction(tmp_path):
    graph = _policy_graph()
    reloaded = _roundtrip(graph, tmp_path)
    u, v, key = _single_edge(reloaded)
    reloaded[u][v][key]["motor_vehicle"] = "yes"

    with pytest.raises(PilotExtractionError, match="motor_vehicle"):
        _validate_graphml_roundtrip(graph, reloaded, _settings())
