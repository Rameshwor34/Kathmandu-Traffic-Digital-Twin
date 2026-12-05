"""Shared fixtures for SUMO conversion tests.

All graphs here are synthetic. None of them represents Kathmandu road geometry.
"""

from __future__ import annotations

import networkx as nx
import pytest
from shapely.geometry import LineString


def _graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.3000, y=27.7000, highway="traffic_signals")
    graph.add_node(2, x=85.3010, y=27.7000)
    graph.add_node(3, x=85.3020, y=27.7000)
    graph.add_node(4, x=85.3020, y=27.7010)

    graph.add_edge(
        1, 2, key=0, osmid=101, highway="primary", maxspeed="50", lanes="2",
        **{"geometry": LineString([(85.3000, 27.7000), (85.3010, 27.7000)])},
    )
    graph.add_edge(
        2, 1, key=0, osmid=101, highway="primary", maxspeed="50",
        **{"geometry": LineString([(85.3010, 27.7000), (85.3000, 27.7000)])},
    )
    graph.add_edge(2, 3, key=0, osmid=102, highway="residential")
    graph.add_edge(2, 3, key=1, osmid=103, highway="residential")
    graph.add_edge(3, 4, key=0, osmid=104, highway="service", maxspeed="20 mph")
    return graph


@pytest.fixture()
def graph() -> nx.MultiDiGraph:
    return _graph()


@pytest.fixture()
def projected_graph() -> nx.MultiDiGraph:
    """A graph already in projected metres, so conversion needs no transform."""
    graph = _graph()
    graph.graph["crs"] = "epsg:32645"
    for node_id, data in graph.nodes(data=True):
        data["x"] = 300000.0 + node_id * 100.0
        data["y"] = 3060000.0
    for _, _, _, data in graph.edges(keys=True, data=True):
        data.pop("geometry", None)
    graph.nodes[4]["y"] = 3060100.0
    return graph
