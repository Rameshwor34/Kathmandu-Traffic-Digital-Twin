"""Tests for the S6 experiment harness. All networks and demand are synthetic."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from traffic_twin.experiments.controllers import CONTROLLERS, NetProgramController, make_controller
from traffic_twin.experiments.demand import (
    DemandGenerationError,
    OdPattern,
    generate_demand,
    od_weights,
    read_routes,
    write_routes,
)
from traffic_twin.experiments.plan import PlanError, fingerprint, load_plan
from traffic_twin.experiments.runner import (
    ExperimentError,
    Timeline,
    approach_edges,
    cohort_metrics,
    run_once,
)
from traffic_twin.experiments.signals import SignalTiming
from traffic_twin.experiments.subnet import cut_subnet, find_gateways, subnet_problems
from traffic_twin.sumo.net_audit import Edge, Junction, Lane, SumoNet, parse_sumo_net
from traffic_twin.sumo.netconvert import find_netconvert, sumo_home

REPO = Path(__file__).resolve().parents[2]
PILOT = REPO / "configs" / "experiments" / "s6_pilot.yaml"
WEIGHT = {"primary": 2.0}
TIMING = SignalTiming(3, 2, 6, 60)


def _edge(name, start, end, length=100.0):
    return Edge(name, start, end, "highway.primary", (Lane(10.0, length, None, None),))


# ---------------------------------------------------------------- pure logic


def test_cohort_uses_the_schedule_and_counts_every_vehicle(tmp_path):
    path = tmp_path / "t.xml"
    path.write_text(
        """<tripinfos>
        <tripinfo id="early" timeLoss="999" departDelay="0" duration="9" arrival="50"/>
        <tripinfo id="done" timeLoss="10" departDelay="5" duration="60" arrival="200"/>
        <tripinfo id="driving" timeLoss="100" departDelay="0" duration="80" arrival="-1"/>
        </tripinfos>""",
        encoding="utf-8",
    )
    departures = {"early": 10.0, "done": 100.0, "driving": 150.0, "outside": 199.0, "late": 200.0}
    metrics = cohort_metrics(departures, path, Timeline(100, 100, 50))
    assert (metrics["cohort"], metrics["finished"]) == (3, 1)
    assert (metrics["unfinished"], metrics["never_inserted"]) == (1, 1)
    # done 15, driving 100, outside waited from 199 to the end at 250
    assert metrics["mean_delay_s"] == pytest.approx((15 + 100 + 51) / 3, abs=1e-3)
    assert metrics["p95_delay_s"] == 100
    assert metrics["mean_travel_time_finished_s"] == 60


def test_an_empty_cohort_is_an_error(tmp_path):
    with pytest.raises(ExperimentError, match="no vehicle"):
        cohort_metrics({"a": 1.0}, tmp_path / "x.xml", Timeline(100, 100, 0))


def test_timeline_is_validated():
    assert Timeline(10, 20, 5).window == (10, 30) and Timeline(10, 20, 5).end == 35
    with pytest.raises(ExperimentError):
        Timeline(0, 0, 10)


def test_approach_edges_stop_at_the_reach_and_at_other_signals():
    net = SumoNet(
        junctions={n: Junction(n, "priority", 0, 0) for n in ("S", "T", "a", "b", "c")},
        edges={
            e.id: e
            for e in (
                _edge("aS", "a", "S"), _edge("ba", "b", "a"), _edge("cb", "c", "b"),
                _edge("TS", "T", "S"), _edge("aT", "a", "T"),
            )
        },
    )
    result = approach_edges(net, ["S", "T"], 150.0)
    assert result["S"] == ["TS", "aS", "ba"]  # cb starts 200 m away; ba is shared, goes to S
    assert result["T"] == ["aT"]


def test_pilot_config_expands_to_unique_runs():
    plan = load_plan(PILOT)
    assert len(plan.runs) == 1 * 3 * 5 * 3
    assert len({r.run_id for r in plan.runs}) == len(plan.runs)
    assert plan.runs[0].run_id == "placeholder/balanced_01000/seed_0042"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda c: c["demand"].update(observed=True), "observed"),
        (lambda c: c.update(seeds=[1, 1]), "seeds"),
        (lambda c: c["controllers"][0].update(kind="magic"), "magic"),
        (lambda c: c["controllers"][0].update(name="../x"), "names"),
        (lambda c: c["demand"].update(levels_veh_h=[0]), "positive"),
        (lambda c: c.pop("timeline"), "incomplete"),
    ],
)
def test_bad_configs_are_refused(tmp_path, change, message):
    config = yaml.safe_load(PILOT.read_text(encoding="utf-8"))
    change(config)
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(PlanError, match=message):
        load_plan(path)


def test_fingerprint_follows_inputs_and_code():
    plan = load_plan(PILOT)
    base = fingerprint(plan, plan.runs[0], net_sha256="n", code_sha256="c")
    assert base == fingerprint(plan, plan.runs[0], net_sha256="n", code_sha256="c")
    assert base != fingerprint(plan, plan.runs[0], net_sha256="n", code_sha256="other")
    assert base != fingerprint(plan, plan.runs[1], net_sha256="n", code_sha256="c")


def test_unknown_controller_is_refused():
    assert isinstance(make_controller("net_program"), NetProgramController)
    with pytest.raises(ValueError, match="unknown controller"):
        make_controller("nope")


# --------------------------------------------------------------- with real SUMO


@pytest.fixture(scope="module")
def grid(tmp_path_factory):
    """A 5x5 grid and its 3x3 core, whose middle junction is signalised."""
    home = sumo_home()
    tool = next((p for p in (home / "bin" / n for n in ("netgenerate.exe", "netgenerate"))
                 if p.is_file()), None) if home else None
    if tool is None:
        pytest.skip("netgenerate not found")
    folder = tmp_path_factory.mktemp("grid")
    parent_path, core_path = folder / "parent.net.xml", folder / "core.net.xml"
    subprocess.run(
        [str(tool), "--grid", "--grid.number", "5", "--grid.length", "150", "--lefthand",
         "--tls.set", "C2", "--default.type", "highway.primary", "-o", str(parent_path)],
        check=True, capture_output=True,
    )
    cut_subnet(parent_path, (200, 200, 400, 400), core_path)
    return parse_sumo_net(parent_path), parse_sumo_net(core_path), core_path


@pytest.mark.requires_sumo
@pytest.mark.skipif(find_netconvert() is None, reason="SUMO not installed")
class TestWithSumo:
    def _demand(self, grid, tmp_path, *, seed=1, level=600, duration=300, name="r"):
        parent, core, path = grid
        gateways = find_gateways(parent, core, ["primary"])
        trips = generate_demand(
            core, gateways, OdPattern("p", {}), WEIGHT,
            vehicles_per_hour=level, duration_s=duration, seed=seed,
        )
        routes = tmp_path / f"{name}.rou.xml"
        write_routes(path, trips, routes)
        return trips, routes

    def test_cut_is_faithful_and_damage_is_noticed(self, grid):
        parent, core, _ = grid
        assert len(core.edges) < len(parent.edges)
        assert subnet_problems(parent, core, ["C2"]) == []
        assert any("signals differ" in p for p in subnet_problems(parent, core, ["B2"]))
        logic = core.tl_logics["C2"]
        core.tl_logics["C2"] = {**logic, "phases": logic["phases"][:-1]}
        try:
            assert any("program changed" in p for p in subnet_problems(parent, core, ["C2"]))
        finally:
            core.tl_logics["C2"] = logic

    def test_gateways_cover_all_sides_both_ways(self, grid):
        parent, core, _ = grid
        gateways = find_gateways(parent, core, ["primary"])
        for direction in ("in", "out"):
            sides = {g.side for g in gateways if g.direction == direction}
            assert sides == {"north", "south", "east", "west"}
        assert find_gateways(parent, core, ["secondary"]) == []

    def test_od_pattern_multiplies_and_can_exclude(self, grid):
        parent, core, _ = grid
        gateways = find_gateways(parent, core, ["primary"])
        side = {(g.edge, g.direction): g.side for g in gateways}
        base = od_weights(core, gateways, OdPattern("b", {}), WEIGHT, "passenger")
        scaled = od_weights(
            core, gateways, OdPattern("s", {"north-south": 3, "west-east": 0}), WEIGHT, "passenger"
        )
        for (a, b), weight in base.items():
            pair = f"{side[(a, 'in')]}-{side[(b, 'out')]}"
            factor = {"north-south": 3, "west-east": 0}.get(pair, 1)
            assert scaled.get((a, b), 0) == weight * factor
            assert core.edges[a].from_node != core.edges[b].to_node
        with pytest.raises(DemandGenerationError, match="unknown pairs"):
            od_weights(core, gateways, OdPattern("x", {"up-down": 1}), WEIGHT, "passenger")

    def test_demand_is_reproducible_to_the_byte(self, grid, tmp_path):
        trips, first = self._demand(grid, tmp_path, name="a")
        _, second = self._demand(grid, tmp_path, name="b")
        _, other = self._demand(grid, tmp_path, name="c", seed=2)
        assert first.read_bytes() == second.read_bytes() != other.read_bytes()
        assert 25 <= len(trips) <= 80  # 50 expected
        routed = {v: edges for v, _, edges in read_routes(first)}
        assert all(routed[t.id][0] == t.from_edge and routed[t.id][-1] == t.to_edge for t in trips)

    def test_run_is_deterministic_and_the_controller_matters(self, grid, tmp_path, monkeypatch):
        _, core, path = grid
        _, routes = self._demand(grid, tmp_path)

        class AllRed:
            def __init__(self):
                self.steps = []

            def start(self, conn, signals):
                for s in signals:
                    conn.trafficlight.setRedYellowGreenState(
                        s, "r" * len(conn.trafficlight.getRedYellowGreenState(s))
                    )

            def step(self, conn, time_s):
                self.steps.append(time_s)

        blocker = AllRed()
        monkeypatch.setitem(CONTROLLERS, "all_red", lambda parameters, context: blocker)

        def run(kind, name):
            metrics = run_once(
                net_path=path, net=core, routes_path=routes, controller=make_controller(kind),
                signals=["C2"], timeline=Timeline(60, 180, 120), seed=1, workdir=tmp_path / name,
                timing=TIMING,
            )
            metrics.pop("wall_seconds")
            return metrics

        first = run("net_program", "one")
        assert first == run("net_program", "two")
        assert first["cohort"] == first["finished"] + first["unfinished"] + first["never_inserted"]
        assert first["finished"] > 0 and first["collisions"] == 0
        blocked = run("all_red", "three")
        assert blocker.steps == [float(t) for t in range(1, 361)]
        assert blocked["mean_delay_s"] > 2 * first["mean_delay_s"]
        assert blocked["per_signal"]["C2"]["mean_queue_veh"] > first["per_signal"]["C2"]["mean_queue_veh"]

    def test_a_missing_signal_fails_cleanly(self, grid, tmp_path):
        _, core, path = grid
        _, routes = self._demand(grid, tmp_path)
        with pytest.raises((ExperimentError, ValueError)):
            run_once(
                net_path=path, net=core, routes_path=routes,
                controller=make_controller("net_program"), signals=["nope"],
                timeline=Timeline(0, 60, 0), seed=1, workdir=tmp_path / "bad", timing=TIMING,
            )
