"""Tests for the Kathmandu network policy, restrictions and corridor (S5b)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from traffic_twin.sumo.corridor import CorridorError, load_corridor, verify_corridor
from traffic_twin.sumo.kathmandu_net import (
    KathmanduNetError,
    LaneUse,
    access_decision,
    forbidden_turns,
    lane_use_problems,
    load_policy,
    prepare_osm,
    render_closures,
    render_joins,
    render_lane_use,
    render_typemap,
    restriction_turn,
)
from traffic_twin.sumo.lane_policy import DEFAULT_SPEED_KMH_BY_CLASS
from traffic_twin.sumo.net_audit import (
    Connection,
    Edge,
    Junction,
    Lane,
    SumoNet,
    parse_sumo_net,
    read_osm_tags,
)
from traffic_twin.sumo.netconvert import (
    find_netconvert,
    patch_network,
    run_netconvert,
    strip_generation_header,
    sumo_home,
)

REPO = Path(__file__).resolve().parents[2]
POLICY = REPO / "configs" / "sumo" / "kathmandu_net.yaml"
CORRIDOR = REPO / "configs" / "experiments" / "s6_corridor.yaml"
FIXTURE = REPO / "tests" / "data" / "mini_kathmandu.osm.xml"

# A crossroads at node 5: way 10 runs west-east through it as two ways (10, 11),
# way 12 goes north, way 13 is a private service road, way 14 is motorcycles only.
CROSS = """<osm version="0.6">
  <node id="1" lat="27.7000" lon="85.3000"/><node id="5" lat="27.7000" lon="85.3010"/>
  <node id="2" lat="27.7000" lon="85.3020"/><node id="3" lat="27.7010" lon="85.3010"/>
  <node id="4" lat="27.6990" lon="85.3010"/><node id="6" lat="27.7010" lon="85.3000"/>
  <way id="10"><nd ref="1"/><nd ref="5"/><tag k="highway" v="primary"/><tag k="maxspeed" v="80"/></way>
  <way id="11"><nd ref="5"/><nd ref="2"/><tag k="highway" v="primary"/></way>
  <way id="12"><nd ref="5"/><nd ref="3"/><tag k="highway" v="service"/></way>
  <way id="13"><nd ref="5"/><nd ref="4"/><tag k="highway" v="service"/><tag k="access" v="private"/></way>
  <way id="14"><nd ref="3"/><nd ref="6"/><tag k="highway" v="residential"/>
    <tag k="motor_vehicle" v="no"/><tag k="motorcycle" v="yes"/></way>
</osm>
"""


def _relation(kind="no_right_turn", frm=10, via=5, to=12, via_type="n"):
    return {
        "id": 900,
        "tags": {"type": "restriction", "restriction": kind},
        "members": [
            {"type": "w", "ref": frm, "role": "from"},
            {"type": via_type, "ref": via, "role": "via"},
            {"type": "w", "ref": to, "role": "to"},
        ],
    }


@pytest.fixture()
def policy():
    return load_policy(POLICY)


def test_config_and_lane_policy_agree(policy):
    assert policy.cap_kmh == 50
    for name, speed in policy.default_kmh.items():
        assert DEFAULT_SPEED_KMH_BY_CLASS[name] == speed, name


def test_unquoted_no_and_excessive_defaults_are_refused(tmp_path):
    raw = yaml.safe_load(POLICY.read_text(encoding="utf-8"))
    path = tmp_path / "p.yaml"
    raw["access"]["closed_values"] = [False, "private"]
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(KathmanduNetError, match="quote"):
        load_policy(path)
    raw["access"]["closed_values"] = ["no"]
    raw["speed"]["default_kmh_by_class"]["trunk"] = 80
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(KathmanduNetError, match="trunk"):
        load_policy(path)


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({}, "open"),
        ({"access": "private"}, "closed"),
        ({"access": "private", "motor_vehicle": "yes"}, "open"),  # specific key wins
        ({"access": "yes", "motorcar": "no"}, "closed"),
        ({"access": "customers"}, "open"),
        ({"motor_vehicle": "no", "motorcycle": "yes"}, "motorcycle_only"),
        ({"access": "no", "motorcycle": "no"}, "closed"),
    ],
)
def test_access_decisions(tags, expected, policy):
    assert access_decision(tags, policy) == expected


def test_prepare_osm_keeps_the_original_values(tmp_path, policy):
    source, out = tmp_path / "in.xml", tmp_path / "out.xml"
    source.write_text(CROSS, encoding="utf-8")
    before = source.read_bytes()
    report = prepare_osm(
        source, out, policy, [_relation(), _relation(to=999), _relation(via_type="w")]
    )
    assert source.read_bytes() == before
    assert report == {
        "ways": 5,
        "ways_speed_capped": 1,
        "ways_closed_to_general_traffic": 1,
        "ways_motorcycle_only": 1,
        "turn_restrictions_added": 1,
        "turn_restrictions_unusable": 2,
    }
    ways = {
        w.get("id"): {t.get("k"): t.get("v") for t in w.findall("tag")}
        for w in ET.parse(out).getroot().iter("way")
    }
    assert ways["10"]["maxspeed"] == "50" and ways["10"]["ktdt:original_maxspeed"] == "80"
    assert ways["13"]["access"] == "no" and ways["13"]["ktdt:original_access"] == "private"
    assert ways["14"]["motorcycle"] == "yes"
    with pytest.raises(KathmanduNetError, match="already contains relations"):
        prepare_osm(out, tmp_path / "again.xml", policy)


def test_malformed_restrictions_are_unusable():
    assert restriction_turn(_relation()) == ("no_right_turn", "10", "5", "12")
    assert restriction_turn(_relation(kind="sometimes")) is None
    missing = _relation()
    missing["members"].pop()
    assert restriction_turn(missing) is None


def _net(connections):
    lane = (Lane(10.0, 50.0, None, None),)
    return SumoNet(
        junctions={i: Junction(i, "priority", 0, 0) for i in "156"},
        edges={
            "10#1": Edge("10#1", "1", "5", "t", lane),
            "12": Edge("12", "5", "6", "t", lane),
            "11": Edge("11", "5", "1", "t", lane),
        },
        connections=[Connection(a, b, 0, 0, None, "s", None) for a, b in connections],
    )


def test_forbidden_turns_finds_no_and_only_violations():
    both = _net([("10#1", "12"), ("10#1", "11")])
    assert len(forbidden_turns(both, [_relation()])["violated"]) == 1
    only = _relation(kind="only_straight_on", to=11)
    assert forbidden_turns(both, [only])["violated"][0]["connections"] == 1
    allowed = _net([("10#1", "11")])
    assert forbidden_turns(allowed, [_relation(), only])["violated"] == []
    assert forbidden_turns(allowed, [_relation(via=77)])["not_locatable"] == 1


def test_a_join_needs_nodes_that_exist(policy):
    with pytest.raises(KathmanduNetError, match="not in the network"):
        render_joins(policy, _net([]))


def test_corridor_file_is_valid_and_still_unverified():
    corridor = load_corridor(CORRIDOR)
    assert [j["id"] for j in corridor["junctions"]] == [
        "313286659", "durbar_marg", "31151322", "296319783",
    ]
    assert all(j["field_status"] == "unverified" for j in corridor["junctions"])


def test_corridor_without_field_status_is_refused(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("id: x\njunctions: [{id: 'a'}, {id: 'b'}]\n", encoding="utf-8")
    with pytest.raises(CorridorError, match="field_status"):
        load_corridor(path)


def test_corridor_problems_are_reported():
    net = _net([])
    net.net_offset = (0.0, 0.0)
    corridor = {
        "id": "x",
        "junctions": [
            {"id": "1", "field_status": "unverified"},
            {"id": "5", "field_status": "unverified"},
        ],
    }
    problems = verify_corridor(net, corridor)["problems"]
    assert any("not a signalised junction" in p for p in problems)


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
def test_netconvert_honours_every_decision(tmp_path, policy):
    source, osm = tmp_path / "in.xml", tmp_path / "v2.osm.xml"
    source.write_text(CROSS, encoding="utf-8")
    relation = _relation(to=11, kind="no_straight_on")
    prepare_osm(source, osm, policy, [relation])
    overrides = tmp_path / "k.typ.xml"
    overrides.write_text(render_typemap(policy), encoding="utf-8")
    typemap = sumo_home() / "data" / "typemap" / "osmNetconvert.typ.xml"
    run_netconvert(osm, tmp_path / "n.net.xml", extra_args=["--type-files", f"{typemap},{overrides}"])
    closures, counts = render_closures(
        parse_sumo_net(tmp_path / "n.net.xml"), read_osm_tags(osm).way_tags
    )
    assert counts["closed"] >= 1 and counts["motorcycle_only"] >= 1
    (tmp_path / "c.edg.xml").write_text(closures, encoding="utf-8")
    patch_network(tmp_path / "n.net.xml", tmp_path / "p.net.xml", edge_file=tmp_path / "c.edg.xml")
    net = parse_sumo_net(tmp_path / "p.net.xml")
    way = {e.way_id: e for e in net.edges.values()}
    assert way["10"].lanes[0].speed == pytest.approx(50 / 3.6, abs=0.01)
    assert way["11"].lanes[0].speed == pytest.approx(50 / 3.6, abs=0.01)
    assert way["12"].allows("passenger") and way["12"].allows("motorcycle")
    assert not way["12"].allows("bus") and not way["12"].allows("truck")
    assert not any(way["13"].allows(v) for v in ("passenger", "bus", "motorcycle"))
    assert way["14"].allows("motorcycle") and not way["14"].allows("passenger")
    assert forbidden_turns(net, [relation]) == {"checked": 1, "not_locatable": 0, "violated": []}


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
def test_joining_nodes_keeps_the_rest_in_place(tmp_path):
    base_path, joined = tmp_path / "b.net.xml", tmp_path / "j.net.xml"
    source = tmp_path / "in.xml"
    source.write_text(CROSS, encoding="utf-8")
    run_netconvert(source, base_path)
    base = parse_sumo_net(base_path)
    a, b = base.junctions["5"], base.junctions["3"]
    nodes = tmp_path / "j.nod.xml"
    nodes.write_text(
        f'<nodes><join id="merged" type="traffic_light" x="{(a.x + b.x) / 2}" '
        f'y="{(a.y + b.y) / 2}" nodes="5 3"/></nodes>',
        encoding="utf-8",
    )
    patch_network(base_path, joined, node_file=nodes)
    net = parse_sumo_net(joined)
    assert "merged" in net.tl_logics and "5" not in net.junctions
    assert net.net_offset == base.net_offset
    for name in ("1", "2"):
        assert net.junctions[name].x == pytest.approx(base.junctions[name].x, abs=0.05)
        assert net.junctions[name].y == pytest.approx(base.junctions[name].y, abs=0.05)


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
def test_stripped_networks_are_byte_identical(tmp_path):
    digests = set()
    for name in ("a", "b"):
        path = tmp_path / name / "n.net.xml"
        run_netconvert(FIXTURE, path)
        before = parse_sumo_net(path)
        strip_generation_header(path)
        assert parse_sumo_net(path).edges == before.edges
        digests.add(path.read_bytes())
    assert len(digests) == 1
    with pytest.raises(Exception, match="no netconvert header"):
        strip_generation_header(path)


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
def test_lane_use_replaces_one_approach_only(tmp_path, policy):
    nodes, edges = tmp_path / "x.nod.xml", tmp_path / "x.edg.xml"
    nodes.write_text(
        "<nodes>" + "".join(
            f'<node id="{n}" x="{x}" y="{y}"/>'
            for n, x, y in (("c", 0, 0), ("w", -100, 0), ("e", 100, 0), ("n", 0, 100))
        ) + "</nodes>", encoding="utf-8")
    edges.write_text(
        '<edges><edge id="in" from="w" to="c" numLanes="3"/><edge id="back" from="c" to="w"/>'
        '<edge id="east" from="c" to="e"/><edge id="north" from="c" to="n"/>'
        '<edge id="south_in" from="n" to="c"/></edges>', encoding="utf-8")
    import subprocess

    base = tmp_path / "b.net.xml"
    subprocess.run([str(find_netconvert()), "-n", str(nodes), "-e", str(edges), "--lefthand",
                    "-o", str(base)], check=True, capture_output=True)
    before = parse_sumo_net(base)
    good = replace(policy, lane_use=(
        LaneUse("in", ((0, "north", 0), (1, "north", 0), (2, "east", 0), (2, "back", 0))),))
    patch, out = tmp_path / "l.con.xml", tmp_path / "o.net.xml"
    patch.write_text(render_lane_use(good, before), encoding="utf-8")
    patch_network(base, out, connection_file=patch)
    after = parse_sumo_net(out)
    assert lane_use_problems(good, before, after) == []
    if lane_use_problems(good, before, before) == []:
        pytest.fail("the check cannot tell a patched network from an unpatched one")
    for bad, message in (
        (LaneUse("in", ((0, "north", 0), (1, "east", 0))), "same movements"),
        (LaneUse("in", ((0, "north", 0), (0, "east", 0), (0, "back", 0))), "every lane"),
        (LaneUse("gone", ()), "not in the network"),
    ):
        with pytest.raises(KathmanduNetError, match=message):
            render_lane_use(replace(policy, lane_use=(bad,)), before)
