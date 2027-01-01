from pathlib import Path
import json
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import core120_routes as routes


def test_directed_connectors_and_access(tmp_path):
    net = tmp_path/"tiny.net.xml"
    net.write_text("""<net><location netOffset="-334488.94,-3066643.29"/>
        <edge id="a"><lane id="a_0" shape="0,0 1,0 1,0"/></edge>
        <edge id=":bend"><lane id=":bend_0" shape="1,0 1,1"/></edge>
        <edge id="b"><lane id="b_0" shape="1,1 0,0" allow="motorcycle"/></edge>
        <edge id="c"><lane id="c_0" shape="400,0 400,2"/></edge>
        <edge id="d"><lane id="d_0" shape="1,0 0,0" disallow="motorcycle"/></edge>
        <edge id="e"><lane id="e_0" shape="1,0 100000,0"/></edge>
        <connection from="a" fromLane="0" to="b" toLane="0" via=":bend_0"/>
        <connection from=":bend" fromLane="0" to="b" toLane="0"/>
        <connection from="b" fromLane="0" to="a" toLane="0"/>
        <connection from="a" fromLane="0" to="c" toLane="0"/>
        <connection from="a" fromLane="0" to="d" toLane="0"/>
        <connection from="a" fromLane="0" to="e" toLane="0"/>
        </net>""")
    graph, drop = routes.read_graph(net)
    assert graph["a_0"] == ([(0, 0), (1, 0)], [":bend_0"])
    assert set(graph) == {"a_0", ":bend_0", "b_0"}
    assert drop == {"discontinuous": 1, "outside_component": 1}
    file = tmp_path/"sample.bin"
    routes.encode(graph, file)
    assert struct.unpack_from("<4siBHH", file.read_bytes()) == (b"KTR2", 3, 1, 2, 1)


def test_empty_graph_refused(tmp_path):
    path = tmp_path/"none.xml"
    path.write_text('<net><location netOffset="0,0"/></net>')
    with pytest.raises(ValueError):
        routes.read_graph(path)


def test_route_snapshot():
    summary = json.loads(routes.REFERENCE.read_text())
    assert summary["network_sha256"] == json.loads((routes.REFERENCE.parent/"lanes.json").read_text())["hashes"][routes.NET.name]
    assert 0 < summary["internal"] < summary["lanes"] <= summary["links"]
    assert summary["max_join_m"] <= .15
    assert summary["size"] == 8+5*summary["lanes"]+8*summary["vertices"]+4*summary["links"]
    cache = routes.OUT/"navigation.bin"
    if cache.exists():
        assert routes.sha(cache) == summary["sha256"]
