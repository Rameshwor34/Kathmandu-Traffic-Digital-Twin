"""R3 comparison rule and partial detection on small fixtures."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("networkx")


@pytest.fixture
def scripts(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(Path(__file__).resolve().parents[2] / "scripts"), *sys.path])
    import analyse_r3
    import run_r3
    return SimpleNamespace(analyse=analyse_r3, run=run_r3)


def table(actuated, pressure, level=2500, arms=None):
    base = dict(fixed_time=90, coordinated=80, webster=50, actuated=actuated, max_pressure=pressure)
    return {("balanced", level, a): {s: v + s / 1000 for s in range(511, 521)}
            for a, v in base.items() if not arms or a in arms}


def test_flip_at_high_demand_changes_the_picture(scripts):
    cases, _ = scripts.analyse.compare(table(20, 30), table(35, 30), "x")
    assert (cases[0]["leader_changed"], cases[0]["gap_flipped"], cases[0]["gap_s"]) == (1, 1, 5)
    assert scripts.analyse.verdict(cases)
    # The same flip below 2,500 veh/h in one case is not enough.
    cases, _ = scripts.analyse.compare(table(20, 30, 1500), table(35, 30, 1500), "x")
    assert not scripts.analyse.verdict(cases)


def test_missing_arms_fall_back_to_the_baseline(scripts):
    cases, arms = scripts.analyse.compare(table(20, 30), table(0, 40, arms={"max_pressure"}), "detect10")
    assert cases[0]["gap_s"] == -20 and cases[0]["leader"] == "actuated"
    assert {a["arm"]: a["change_s"] for a in arms} == dict(
        fixed_time=0, coordinated=0, webster=0, actuated=0, max_pressure=10)


def test_missed_vehicles_are_fixed_and_match_the_rate(scripts):
    controller = scripts.run.PartialDetection({"miss": 0.2, "seed": 511}, SimpleNamespace())
    seen = [controller.missed(f"v{i:06d}") for i in range(5000)]
    assert seen == [controller.missed(f"v{i:06d}") for i in range(5000)]
    assert sum(seen) / 5000 == pytest.approx(0.2, abs=0.02)


def test_half_second_wrapper_sums_events_over_both_steps(scripts):
    class Sim:
        def __init__(self):
            self.now, self.command = 0.0, None
            self.simulation = SimpleNamespace(
                getArrivedNumber=lambda: 1, getStartingTeleportNumber=lambda: int(self.now == 0.5),
                getCollidingVehiclesNumber=lambda: 0, getTime=lambda: self.now)

        def start(self, command):
            self.command = command

        def simulationStep(self):  # noqa: N802
            self.now += 0.5

    sim = Sim()
    wrapped = scripts.run.HalfSecond(sim)
    wrapped.start(["sumo", "--step-length", "1", "--seed", "3"])
    assert sim.command == ["sumo", "--step-length", "0.5", "--seed", "3"]
    wrapped.simulationStep()
    assert wrapped.simulation.getTime() == 1.0
    assert wrapped.simulation.getArrivedNumber() == 2
    assert wrapped.simulation.getStartingTeleportNumber() == 1
    wrapped.simulationStep()
    assert wrapped.simulation.getStartingTeleportNumber() == 0


def test_vehicle_type_attributes_default_and_override(scripts):
    source = '<vType id="bus" length="10"/><vType id="motorcycle" length="2"/><vehicle id="v"/>'
    out = scripts.run.with_types(source, {"*": 'x="1"', "motorcycle": 'x="2"'})
    assert out == '<vType id="bus" length="10" x="1"/><vType id="motorcycle" length="2" x="2"/><vehicle id="v"/>'


def test_validity_check_reads_only_the_stated_runs(scripts):
    row = dict(level_veh_h="1500", family="actuated", collisions="0", signal_violations="0", unfinished="0")
    ignored = [dict(row, level_veh_h="2500", collisions="9"), dict(row, family="fixed_time", unfinished="9")]
    assert scripts.run.valid([row, *ignored])
    for key in ("collisions", "signal_violations", "unfinished"):
        assert not scripts.run.valid([row, dict(row, **{key: "1"})])
    assert not scripts.run.valid(ignored)


def test_width_patch_touches_only_tagged_road_lanes_outside_the_range(scripts):
    import xml.etree.ElementTree as ET

    import build_width_copy as build
    net = ET.fromstring('<net><edge id=":j" function="internal"><lane id=":j_0" index="0" width="2.25"/></edge>'
                        '<edge id="a"><lane id="a_0" index="0" width="2.25"/><lane id="a_1" index="1" width="3.20"/>'
                        '</edge><edge id="b"><lane id="b_0" index="0" width="7.00"/></edge>'
                        '<edge id="c"><lane id="c_0" index="0"/></edge></net>')
    text, changed = build.patch(net)
    assert dict(changed) == dict(widened=1, narrowed=1)
    assert [(e.get("id"), [(x.get("index"), x.get("width")) for x in e]) for e in ET.fromstring(text)] == [
        ("a", [("0", "3.00")]), ("b", [("0", "3.50")])]


def test_unseen_vehicles_get_an_identical_type_and_match_max_pressure(scripts):
    source = ('<routes>\n    <vType id="bus" length="10" accel="1"/>\n'
              + "".join(f'<vehicle id="v{i:06d}" type="bus" depart="0"><route edges="a"/></vehicle>\n' for i in range(400))
              + "</routes>")
    out = scripts.run.with_unseen(source, 0.2, 511)
    assert '<vType id="bus" length="10" accel="1"/>' in out
    assert '<vType id="bus_unseen" length="10" accel="1"/>' in out
    blind = scripts.run.PartialDetection({"miss": 0.2, "seed": 511}, SimpleNamespace())
    for i in range(400):
        name = f"v{i:06d}"
        assert (f'id="{name}" type="bus_unseen"' in out) == blind.missed(name)
    assert scripts.run.with_unseen(source, 0, 511).count("bus_unseen") == 1


def test_partial_actuated_passes_the_seen_types_to_sumo(scripts, monkeypatch):
    made = []
    light = SimpleNamespace(Logic=lambda *a: made.append(a), setProgram=1)

    def start(self, conn, signals):
        conn.trafficlight.Logic("x", 3, 0, [], {"max-gap": "5"})
        assert conn.trafficlight.setProgram == 1
    monkeypatch.setattr(scripts.run.ActuatedController, "start", start)
    scripts.run.PartialActuated({}, SimpleNamespace()).start(SimpleNamespace(trafficlight=light), ["s"])
    assert made[0][4]["max-gap"] == "5" and "motorcycle" in made[0][4]["vTypes"]
    assert "unseen" not in made[0][4]["vTypes"]


def test_lane_remap_keeps_movements_in_kerb_order(scripts):
    import build_capacity_copy as build
    assert [build.spread(4, 3, i) for i in range(4)] == [[0], [0], [1], [2]]
    assert [build.spread(1, 2, 0), build.spread(2, 3, 0), build.spread(2, 3, 1)] == [[0, 1], [0, 1], [2]]
    assert build.remap([(0, 0), (1, 1)], 2, 1, 2, 2) == [(0, 0), (0, 1)]
    assert build.remap([(0, 0), (0, 1), (0, 2), (0, 3)], 1, 1, 4, 3) == [(0, 0), (0, 1), (0, 2)]
    for pairs in ([(0, 0)], [(0, 0), (1, 1)], [(1, 0)]):
        for new_from in (1, 2, 3):
            for new_to in (1, 2, 3):
                out = build.remap(pairs, 2, new_from, 2, new_to)
                assert out and out == sorted(out)
                assert all(a[1] <= b[1] for a, b in zip(out, out[1:]))


def test_split_lanes_keep_turning_paths_apart(scripts):
    """A lane split in two gives left turns to the kerb lane and right turns to the inner lane."""
    import build_capacity_copy as build
    moves = {"left": ("l", [(0, 0)]), "ahead": ("s", [(0, 0)]), "right": ("r", [(0, 0)]), "back": ("T", [(0, 0)])}
    lanes = {"left": (1, 1), "ahead": (1, 2), "right": (1, 1), "back": (1, 2)}
    out = build.approach(moves, (1, 2), lanes)
    assert out == {"left": [(0, 0)], "ahead": [(0, 0), (1, 1)], "right": [(1, 0)], "back": [(1, 1)]}
    # Without a movement straight on, every lane still leads somewhere.
    del moves["ahead"], moves["back"]
    assert build.approach(moves, (1, 2), lanes) == {"left": [(0, 0)], "right": [(1, 0)]}
    assert build.approach({"left": moves["left"]}, (1, 2), {"left": (1, 2)}) == {"left": [(0, 0), (1, 1)]}
    # Roads that keep or lose lanes are left to the plain remap.
    assert build.approach({"left": ("l", [(0, 0), (1, 1)])}, (2, 1), {"left": (2, 2)}) == {"left": [(0, 0), (0, 1)]}
    # A one-lane turn into a road that gains lanes enters on its own side and does not fan out.
    into = {"left": moves["left"], "right": moves["right"]}
    assert build.approach(into, (1, 1), dict.fromkeys(into, (1, 2))) == {"left": [(0, 0)], "right": [(0, 1)]}


def test_no_two_connections_of_an_approach_cross(scripts):
    import xml.etree.ElementTree as ET

    import build_capacity_copy as build
    if not build.APART.is_file():
        pytest.skip("the lane-count copy with turns apart is not built")
    root = ET.parse(build.APART).getroot()
    assert build.crossings(root) <= build.crossings(ET.parse(build.NET).getroot())


def test_imagery_network_only_uses_the_recorded_readings(scripts):
    import csv
    import xml.etree.ElementTree as ET

    import build_capacity_copy as build
    folder = build.run_r3.ROOT / "research/evidence"
    seen, used = ({r["road"]: r for r in csv.DictReader((folder / name).open(encoding="utf-8", newline=""))}
                  for name in ("corridor_lanes_imagery.csv", "imagery_network.csv"))
    root = ET.parse(build.NET).getroot()
    plan = build.imagery_plan(root)
    assert {k for k, v in plan.items() if v[2]} == set(used)
    for road, r in seen.items():
        assert len(root.findall(f"edge[@id='{road}']/lane")) == int(r["map_lanes"])
        if r["marked_lanes_seen"]:
            assert int(used[road]["lanes"]) == int(r["marked_lanes_seen"])
        if r["confidence"] == "none":
            assert not r["width_seen_m"] and road not in used
    assert all("assumed" in r["basis"] or "seen" in r["basis"] for r in used.values())
