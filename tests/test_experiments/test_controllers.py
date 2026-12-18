"""Tests for the S7 controllers, stages, clearance, safety monitor and Webster."""

from __future__ import annotations

import subprocess
from collections import Counter
from itertools import cycle, product
from pathlib import Path

import pytest

from traffic_twin.experiments.controllers import (
    ControllerContext,
    MaxPressureController,
    make_controller,
)
from traffic_twin.experiments.demand import (
    OdPattern,
    expected_movement_flow,
    generate_demand,
    write_routes,
)
from traffic_twin.experiments.plan import PlanError, load_plan
from traffic_twin.experiments.runner import Timeline, approach_edges, load_growth, run_once
from traffic_twin.experiments.signals import (
    SafetyMonitor,
    SignalError,
    SignalTiming,
    StageDriver,
    clearance_states,
    stages_from_program,
)
from traffic_twin.experiments.subnet import cut_subnet, find_gateways
from traffic_twin.experiments.webster import (
    Link,
    WebsterError,
    effective_greens,
    optimum_cycle,
    plan,
    stage_flow_ratios,
)
from traffic_twin.sumo.net_audit import parse_sumo_net
from traffic_twin.sumo.netconvert import find_netconvert, sumo_home

REPO = Path(__file__).resolve().parents[2]
TIMING = SignalTiming(3, 2, 6, 60)
BASELINES = {
    "fixed_time": {"default_cycle_s": 60},
    "webster": {"saturation_flow_veh_h_lane": 1800, "permitted_factor": 0.5, "max_cycle_s": 120},
    "actuated": {"max_gap_s": 3.0, "detector_gap_s": 2.0},
    "max_pressure": {"decision_interval_s": 5, "reach_m": 150, "permitted_factor": 0.5},
}


# ------------------------------------------------------------------- Webster


def test_webster_two_phase_worked_example():
    """Flows 400/250, saturation 1250/1000, L = 16 s: C0 = 67.4 s.

    https://byjus.com/question-answer/the-following-observations-were-made-for-a-two-phase-traffic-signal-road-average-normal-flow
    """
    ratios = [400 / 1250, 250 / 1000]
    assert sum(ratios) == pytest.approx(0.57)
    cycle = optimum_cycle(16, sum(ratios))
    assert cycle == pytest.approx(67.4, abs=0.05)
    greens = effective_greens(cycle, 16, ratios)
    assert sum(greens) + 16 == pytest.approx(cycle)
    assert greens[0] / greens[1] == pytest.approx(0.32 / 0.25)


def test_webster_three_phase_worked_example():
    """University of Idaho lab manual: ratios 0.233/0.13/0.256, L = 17 s: 80 s.

    https://www.webpages.uidaho.edu/niatt_labmanual/Chapters/signaltimingdesign/exampleproblems/CycleLengthDetermination.htm
    """
    assert optimum_cycle(17, 0.233 + 0.13 + 0.256) == pytest.approx(80, abs=0.1)


def test_webster_has_no_optimum_at_saturation():
    with pytest.raises(WebsterError, match="no optimum"):
        optimum_cycle(10, 1.0)


def test_plan_respects_minimum_green_and_maximum_cycle():
    small = plan([0.4, 0.01], clearance_s=5, min_green_s=6, max_cycle_s=150)
    assert small.greens_s[1] == 6 and not small.oversaturated
    assert small.cycle_s == 10 + sum(small.greens_s)
    full = plan([0.7, 0.5], clearance_s=5, min_green_s=6, max_cycle_s=150)
    assert full.oversaturated and full.cycle_s == 150
    idle = plan([0.0, 0.0], clearance_s=5, min_green_s=6, max_cycle_s=150)
    assert idle.greens_s == (6, 6)
    with pytest.raises(WebsterError, match="minimum green"):
        plan([0.1] * 4, clearance_s=5, min_green_s=6, max_cycle_s=40)


def test_plan_never_exceeds_the_maximum_and_keeps_minimums():
    for k in range(1, 60):
        ratios = [0.013 * k, 0.2, 0.0007 * k, 0.11]
        result = plan(ratios, clearance_s=5, min_green_s=6, max_cycle_s=150)
        assert result.cycle_s <= 150 and min(result.greens_s) >= 6
        assert result.cycle_s == 20 + sum(result.greens_s)
        if not result.oversaturated:
            exact = min(max(optimum_cycle(20, sum(ratios)), 44), 150)
            assert 0 <= exact - result.cycle_s < 1


def test_flow_ratios_use_lanes_priority_and_the_critical_lane():
    links = [Link("a", 0, "x"), Link("a", 1, "x"), Link("a", 1, "y"), Link("b", 0, "x")]
    flow = {("a", "x"): 360, ("a", "y"): 90, ("b", "x"): 180}
    stages = ["GGgr", "rrrG"]
    ratios = stage_flow_ratios(links, stages, flow, saturation_flow=1800, permitted_factor=0.5)
    # lane a1: half of 360 at 1800, plus 90 yielding at 900
    assert ratios == pytest.approx([180 / 1800 + 90 / 900, 180 / 1800])
    # a protected stage for a->y takes that flow away from the yielding stage
    ratios = stage_flow_ratios(
        links, [*stages, "rrGr"], flow, saturation_flow=1800, permitted_factor=0.5
    )
    assert ratios == pytest.approx([0.1, 0.1, 90 / 1800])
    with pytest.raises(WebsterError, match="never green"):
        stage_flow_ratios(links, ["GGrr", "rrrG"], flow, saturation_flow=1800, permitted_factor=0.5)


# ------------------------------------------------------- stages and clearance


def test_stages_skip_clearance_phases():
    phases = [(30, "GGr"), (3, "yyr"), (2, "rrr"), (20, "rrG"), (3, "rry")]
    assert stages_from_program(phases) == [("GGr", 30), ("rrG", 20)]
    with pytest.raises(SignalError, match="two green"):
        stages_from_program([(30, "GG"), (3, "yy")])


def test_clearance_keeps_only_links_green_in_both_stages():
    yellow, red = clearance_states("GgGr", "rGgG")
    assert yellow == "ygGr"
    assert red == "rGgr"


def test_timing_must_be_whole_and_ordered():
    for bad in ((0, 2, 6, 60), (3, -1, 6, 60), (3, 2, 9, 8), (3.5, 2, 6, 60)):
        with pytest.raises(SignalError):
            SignalTiming(*bad)


class _Light:
    """Records the state shown in each simulated second."""

    def __init__(self):
        self.state = ""
        self.trafficlight = self

    def setRedYellowGreenState(self, signal, state):  # noqa: N802 (TraCI name)
        self.state = state


def _drive(driver, seconds, choose):
    light, shown = _Light(), []
    driver.start(light)
    for _ in range(seconds):
        shown.append(light.state)  # the state during this second
        driver.tick(light)
        if driver.ready:
            choose(driver)
        driver.show(light)
    return shown


def test_driver_timing_to_the_second():
    driver = StageDriver("s", ["Gr", "rG"], TIMING)
    shown = _drive(driver, 24, lambda d: d.request(1 - d.stage))
    assert shown == ["Gr"] * 6 + ["yr"] * 3 + ["rr"] * 2 + ["rG"] * 6 + ["ry"] * 3 + ["rr"] * 2 + ["Gr"] * 2


def test_driver_refuses_early_and_unknown_requests():
    driver = StageDriver("s", ["Gr", "rG"], TIMING)
    with pytest.raises(SignalError, match="minimum green"):
        driver.request(1)
    _drive(driver, 6, lambda d: None)
    with pytest.raises(SignalError, match="no stage"):
        driver.request(2)
    driver.request(0)  # keeping the stage is not a change
    assert driver.ready


@pytest.mark.parametrize("stages", [["GGgr", "rGGr", "rrrG"], ["Gr", "rG"]])
def test_every_transition_satisfies_the_monitor(stages):
    for a, b in product(range(len(stages)), repeat=2):
        monitor, driver = SafetyMonitor(TIMING), StageDriver("s", stages, TIMING)
        order = cycle([a, b])
        for state in _drive(driver, 150, lambda d: d.request(next(order))):
            monitor.observe("s", state)
        assert not monitor.violations and monitor.short_all_red == 0


def test_monitor_catches_each_unsafe_change():
    def check(states):
        monitor = SafetyMonitor(TIMING)
        for state, seconds in states:
            for _ in range(seconds):
                monitor.observe("s", state)
        return dict(monitor.violations), monitor.short_all_red

    cleared = [("rr", 3), ("Gr", 10)]
    assert check([*cleared, ("yr", 3), ("rr", 2), ("rG", 9)]) == ({}, 0)
    assert check([*cleared, ("rr", 5)])[0] == {"red_without_yellow": 1}
    assert check([*cleared, ("yr", 2), ("rr", 5)])[0] == {"short_yellow": 1}
    assert check([("rr", 3), ("Gr", 5), ("yr", 3), ("rr", 3)])[0] == {"short_green": 1}
    assert check([*cleared, ("yr", 3), ("Gr", 9)])[0] == {"yellow_to_green": 1}
    assert check([*cleared, ("yr", 3), ("rG", 9)]) == ({}, 1)
    assert check([*cleared, ("yr", 3), ("rr", 1), ("rG", 9)]) == ({}, 1)


# -------------------------------------------------------------- max pressure


def _pressure_controller():
    context = ControllerContext(TIMING, {}, downstream={("A", "ab"): ("B", "ba")})
    controller = MaxPressureController(BASELINES["max_pressure"], context)
    controller.weights = {"A": [{("in", "ab"): 2.0}, {("side", "out"): 1.0, ("in", "ab"): 0.5}]}
    return controller


def test_pressure_subtracts_the_next_road_but_not_exits():
    controller = _pressure_controller()
    queues = {
        "A": Counter({("in", "ab"): 10, ("side", "out"): 4}),
        "B": Counter({("ba", "x"): 6, ("ba", "y"): 2, ("other", "x"): 50}),
    }
    beyond = (36 + 4) / 8  # each next turn weighted by its own share
    assert controller.pressures("A", queues) == pytest.approx(
        [2 * (10 - beyond), 4 + 0.5 * (10 - beyond)]
    )


def test_controllers_need_a_context():
    for kind in BASELINES:
        with pytest.raises(ValueError, match="ControllerContext"):
            make_controller(kind, BASELINES[kind])


def test_load_growth():
    assert load_growth([0] * 10 + [50] * 20, 10) == 1.0


def test_s7_config_is_complete_and_paired():
    experiment = load_plan(REPO / "configs" / "experiments" / "s7_baselines.yaml")
    assert len(experiment.runs) == 5 * 3 * 5 * 3
    names = {r.controller.name for r in experiment.runs}
    assert names == {"placeholder", *BASELINES}
    per_demand = Counter(r.demand_id for r in experiment.runs)
    assert set(per_demand.values()) == {5}


def test_signal_timing_is_required(tmp_path):
    text = (REPO / "configs" / "experiments" / "s7_baselines.yaml").read_text(encoding="utf-8")
    path = tmp_path / "c.yaml"
    path.write_text(text.replace("min_green_s: 6", "min_green_s: 99"), encoding="utf-8")
    with pytest.raises(PlanError, match="signal_timing"):
        load_plan(path)
    path.write_text(text.split("signal_timing:")[0], encoding="utf-8")
    with pytest.raises(PlanError, match="incomplete"):
        load_plan(path)


# --------------------------------------------------------------- with real SUMO


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    """Two signals in a row inside a 6x5 grid, with one demand file."""
    home = sumo_home()
    tool = next((p for p in (home / "bin" / n for n in ("netgenerate.exe", "netgenerate"))
                 if p.is_file()), None) if home else None
    if tool is None:
        pytest.skip("netgenerate not found")
    folder = tmp_path_factory.mktemp("scene")
    parent_path, net_path = folder / "parent.net.xml", folder / "core.net.xml"
    subprocess.run(
        [str(tool), "--grid", "--grid.x-number", "6", "--grid.y-number", "5", "--grid.length",
         "150", "--lefthand", "--tls.set", "C2,D2", "--default.type", "highway.primary",
         "-o", str(parent_path)], check=True, capture_output=True,
    )
    cut_subnet(parent_path, (200, 200, 550, 400), net_path)
    parent, net = parse_sumo_net(parent_path), parse_sumo_net(net_path)
    gateways, pattern = find_gateways(parent, net, ["primary"]), OdPattern("p", {})
    signals = ["C2", "D2"]
    share = expected_movement_flow(
        net_path, net, gateways, pattern, {"primary": 1.0}, signals, folder / "design.rou.xml",
        hours=1,
    )
    trips = generate_demand(
        net, gateways, pattern, {"primary": 1.0}, vehicles_per_hour=900, duration_s=540, seed=3
    )
    routes = folder / "r.rou.xml"
    write_routes(net_path, trips, routes)
    context = ControllerContext(
        TIMING, {s: net.tl_logics[s]["phases"] for s in signals},
        approach_edges(net, signals, 150.0),
        {("C2", "C2D2"): ("D2", "C2D2"), ("D2", "D2C2"): ("C2", "D2C2")},
        {s: {m: v * 900 for m, v in moves.items()} for s, moves in share.items()},
    )
    return net, net_path, routes, signals, context, share


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
class TestWithSumo:
    @pytest.mark.parametrize("kind", sorted(BASELINES))
    def test_controller_is_safe_active_and_repeatable(self, scene, tmp_path, kind):
        net, net_path, routes, signals, context, _ = scene

        def run(name):
            metrics = run_once(
                net_path=net_path, net=net, routes_path=routes, signals=signals, seed=3,
                controller=make_controller(kind, BASELINES[kind], context), timing=TIMING,
                timeline=Timeline(60, 300, 180), workdir=tmp_path / name,
            )
            metrics.pop("wall_seconds")
            return metrics

        first = run("a")
        assert first == run("b")
        assert first["signal_violations"] == 0, first["violation_kinds"]
        assert first["short_all_red"] == 0
        assert first["finished"] > 0 and first["collisions"] == 0 and first["teleports"] == 0
        for signal in signals:
            assert first["per_signal"][signal]["stage_starts"] >= 5

    def test_expected_flow_is_a_share_of_all_vehicles(self, scene):
        _, _, _, signals, _, share = scene
        for signal in signals:
            assert 0 < sum(share[signal].values()) < 1

    def test_webster_reports_its_plan(self, scene, tmp_path):
        net, net_path, routes, signals, context, _ = scene
        controller = make_controller("webster", BASELINES["webster"], context)
        run_once(
            net_path=net_path, net=net, routes_path=routes, signals=signals, seed=3,
            controller=controller, timing=TIMING, timeline=Timeline(0, 60, 0),
            workdir=tmp_path / "w",
        )
        for item in controller.describe().values():
            clearance = len(item["greens_s"]) * TIMING.clearance_s
            assert item["cycle_s"] == clearance + sum(item["greens_s"])
