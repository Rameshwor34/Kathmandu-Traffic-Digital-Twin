"""Checks of the matched map analysis and vehicle-level service audit."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import audit_service as audit
import joint_information as joint
import probe_information as probe
from analyse_information import OUT, read, volume_signal


def test_switch_requires_an_avoiding_stage():
    links = [SimpleNamespace(to_edge=x) for x in ("east", "west")]
    assert probe.gate_options(["Gr", "rG"], links, {"east"}) == [1]
    assert probe.gate_options(["Gg", "gG"], links, {"east"}) == []
    rows = list(audit.topology("s", ["Gr", "rG"], links, {"east", "west"}))
    assert [r["switch_possible"] for r in rows] == [1, 1, 0]
    with pytest.raises(ValueError):
        probe.gate_options(["G"], links, {"east"})


def test_red_requires_same_vehicle_link_and_consecutive_seconds():
    data = audit.Spells()
    for _ in range(120):
        data.observe([("v", 0, "r"), ("x", 3, "g")])
    data.observe([("v", 1, "r")])
    data.observe([])
    data.observe([("v", 1, "r")])
    data.observe([("v", 1, "y"), ("b", 4, "r")])
    assert data.stats["a_red_spells"] == 3
    assert data.stats["a_red_veh_s"] == 122
    assert data.stats["a_longest_red_s"] == 120
    assert data.stats["a_reach60"] == data.stats["a_reach120"] == 1
    assert data.stats["shared_stopped_veh_s"] == 120
    assert data.stats["shared_red_veh_s"] == 0
    assert data.stats["b_red_veh_s"] == 1


def test_joint_recovers_single_network_and_map_only():
    costs = np.array(
        [[10, 0], [0, 3], [4, 2], [5, 8], [1, 2], [0, 9], [6, 1], [4, 3]], dtype=float
    )
    volumes = np.array([0.8, 1, 1.2, 1, 0.8, 0.8, 1, 1.2])
    result = joint.compare([costs, costs[:, ::-1]], volumes, 0, 20)
    assert result["lane_evsi_s"] == result["lane_holdout_s"] == 0
    for kind in ("band", "both"):
        assert (
            round(result[kind + "_evsi_s"], 4),
            round(result[kind + "_holdout_s"], 4),
        ) == volume_signal(costs, volumes, 20)
    fixed = np.array([[[0, 10]] * 4, [[10, 0]] * 4])
    result = joint.compare(fixed, np.ones(4), 0.25, 0)
    assert result["both_holdout_s"] == result["lane_evsi_s"] == 2.5
    assert result["band_evsi_s"] == 0
    with pytest.raises(ValueError):
        joint.compare(fixed, np.ones(3), 0.5, 0)


def test_unseen_band_falls_back_without_test_leakage():
    # Every band appears only once. The best action on three training rows
    # can be the worst one on the fourth. No observation should change it.
    costs = np.array([[10, 0], [10, 0], [0, 10], [0, 10]])
    assert joint.heldout(costs, np.full(4, 0.25), np.eye(4), np.arange(4)) == 0


def test_paired_tables_and_refinement():
    rows = [r for t in ("low", "medium", "high") for r in joint.analyse(t)]
    assert len(rows) == 324
    assert read(OUT / "joint.csv") == [{k: str(v) for k, v in r.items()} for r in rows]
    lane = {
        (r["tier"], r["pattern"], int(r["level_veh_h"])): float(r["lane_family_evpi_s"])
        for r in read(OUT / "information.csv")
    }
    for r in rows:
        assert r["both_evsi_s"] >= max(r["band_evsi_s"], r["lane_evsi_s"])
        if r["imagery_weight"] == 0.5:
            assert r["lane_evsi_s"] == pytest.approx(
                lane[r["tier"], r["pattern"], r["level_veh_h"]], abs=0.000051
            )


def test_recorded_replay_and_oracle_support():
    rows = read(OUT / "service.csv")
    audit.validate(rows, read(OUT / "follow.csv"))
    options = read(OUT / "gate_options.csv")
    assert len({r["signal"] for r in options}) == 4
    target = [r for r in options if r["signal"] == probe.TARGET]
    assert len(target) == 3 and all(r["n_available"] == "0" for r in target)
    for r in rows:
        for stage in ("a", "b", "shared"):

            def n(field, row=r, prefix=stage):
                return int(row[prefix + "_" + field])

            assert 0 <= n("reach120") <= n("reach60") <= n("red_spells")
            assert n("longest_red_s") <= n("red_veh_s") <= n("stopped_veh_s")
    rows[1]["mean_delay_s"] = "999"
    with pytest.raises(ValueError):
        audit.validate(rows, read(OUT / "follow.csv"))


def test_limit_uses_pressure_choice_on_ties():
    from collections import Counter

    from audit_gate import restrict

    weights = [{("a", "east"): 1}, {("b", "east"): 1, ("c", "west"): 1}]
    queue = Counter({("a", "east"): 1, ("b", "east"): 2, ("c", "west"): 5})
    assert restrict(weights, queue, {"east"}, 1) == 0
    assert restrict(weights, queue, {"east"}, 0) == 0
    assert restrict(weights, Counter(), {"east"}, 1) == 1
    assert restrict(weights, queue, set(), 1) == 1


def test_limited_gate_pairs():
    refs = {r["seed"]: r for r in read(OUT / "service.csv") if r["mode"] == "base"}
    rows = read(OUT / "limited_gate.csv")
    assert len(rows) == len(refs) == 24
    for r in rows:
        base = refs.pop(r["seed"])
        assert r["baseline_s"] == base["mean_delay_s"]
        for k in ("routes_sha256", "cohort", "pattern", "draw", "blocked_seconds"):
            assert r[k] == base[k]
        assert float(r["saved_s"]) == pytest.approx(
            float(r["baseline_s"]) - float(r["mean_delay_s"])
        )
        assert int(r["gate_actions"]) == int(r["changed_switches"]) + int(
            r["changed_holds"]
        )
        assert (
            int(r["gate_actions"])
            <= int(r["warning_decisions"])
            <= int(r["blocked_seconds"])
        )
        if not int(r["gate_actions"]):
            assert float(r["saved_s"]) == 0


def test_resco_warning_requires_another_downstream_signal():
    import coverage_resco

    api = SimpleNamespace(
        edge=SimpleNamespace(
            getLastStepHaltingNumber=lambda e: 1, getLastStepVehicleIDs=lambda e: [e]
        ),
        vehicle=SimpleNamespace(
            getSpeed=lambda v: 0.0,
            getLanePosition=lambda v: 8 if v == "too_far" else 7.5,
            getNextTLS=lambda v: [] if v == "end" else [("b",)],
        ),
    )
    assert coverage_resco.warnings(
        api, {"too_far": {"a"}, "end": {"a"}, "same": {"b"}, "ok": {"a"}}
    ) == {"ok"}
    rows = read(OUT / "resco_coverage.csv")
    assert len(rows) == 12
    for city in ("cologne3", "ingolstadt7"):
        sample = [r for r in rows if r["city"] == city]
        assert {int(r["seed"]) for r in sample} == set(range(601, 607))
        assert len({r["net_sha256"] for r in sample}) == 1
        assert all(0 <= int(r["warning_s"]) <= 3300 for r in sample)


def test_gate_confirmation_and_ledger():
    import review_information as review

    rows = read(OUT / "gate_confirm.csv")
    result = review.gate_stats(rows, range(5, 32))
    assert result["pairs"] == 162
    assert result["affected"] == 25
    assert result["saved_and_95"] == [-0.2185, -4.2665, 4.2696]
    assert result["improved"] == result["worse"] == 12
    rows[0]["routes_sha256"] = "incorrect"
    with pytest.raises(ValueError):
        review.gate_stats(rows, range(5, 32))
    assert review.ledger() == read(review.PAPER / "information_claims.csv")
