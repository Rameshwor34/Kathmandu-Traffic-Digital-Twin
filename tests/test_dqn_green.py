"""Regression checks independent of the local SUMO archives."""
import csv
import json
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def model(monkeypatch):
    from ktdt.milestones import ROOT
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import dqn_green
    return dqn_green


def test_guard_and_frozen_weights(model):
    q = model.Network(10, 3, np.random.default_rng(1))
    weights = json.loads(model.MODEL.read_text())
    for key, param in vars(q).items():
        array = np.asarray(weights[key])
        assert array.shape == param.shape and np.isfinite(array).all()
    assert model.select_action([0, 1, 2], 2, 20) == 2
    assert model.select_action([0, 1, 2], 3, 20) == 0
    assert model.select_action([0, 1, 2], 2, 21) == 0
    assert model.select_action([0, 2, 1], 0, 0) == 1


def test_green_is_set_once_and_clearance_untouched(model, monkeypatch):
    constants = SimpleNamespace(LAST_STEP_VEHICLE_HALTING_NUMBER=1, TL_RED_YELLOW_GREEN_STATE=2)
    monkeypatch.setattr(model, "load_traci", lambda: SimpleNamespace(constants=constants))
    ctx = SimpleNamespace(approaches={"s": ["a"]}, timing=SimpleNamespace(max_green_s=60))
    policy = model.Green(ctx, "12", 0)
    policy.signals = ["s"]
    policy.served = {"s": {"Gr": {"a"}, "rG": {"b"}}}
    policy.main = {"s": {"Gr"}}
    policy.durations["s"] = model.Counter()
    k = policy.constants
    changes = []
    conn = SimpleNamespace(
        edge=SimpleNamespace(getAllSubscriptionResults=lambda: {
            "a": {k.LAST_STEP_VEHICLE_HALTING_NUMBER: 1}}),
        trafficlight=SimpleNamespace(
            getSubscriptionResults=lambda s: {k.TL_RED_YELLOW_GREEN_STATE: state},
            setPhaseDuration=lambda s, d: changes.append((s, d))))
    sequence = ["Gr"]*12 + ["yr"]*3 + ["rr"]*2 + ["rG"]*6 + ["ry"]*3 + ["rr"]*2 + ["Gr"]
    for t, state in enumerate(sequence, 1):
        policy.step(conn, t)
    assert changes == [("s", 11), ("s", 11)]
    assert policy.durations["s"] == {12: 1, 6: 1}
    assert policy.transitions[0][-1] == pytest.approx(model.GAMMA**28)
    state = "yr"
    with pytest.raises(ValueError):
        policy.step(conn, 30)


def test_audit_totals(model):
    rows = json.loads((model.MODEL.parent / "pilot.json").read_text())
    assert len({r["demand"] for r in rows}) == 12
    assert sum(r["teleports"] for r in rows) == 161
    assert all(sum(r["lanes"].values()) == sum(r["reasons"].values()) == r["teleports"]
               for r in rows)


def test_complete_published_comparison(model):
    folder = model.MODEL.parent
    with (folder / "runs.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    hybrid = {r["demand"]: r for r in rows if r["policy"] == "hybrid"}
    assert len(hybrid) == 180
    assert len({(r["policy"], r["demand"]) for r in rows}) == len(rows)
    for row in rows:
        assert row["routes_sha256"] == hybrid[row["demand"]]["routes_sha256"]
        if row["policy"] == "timer_off":
            assert int(row["full_teleports"]) == 0
    pilot = json.loads((folder / "pilot.json").read_text())
    for row in pilot:
        new = hybrid[row["demand"]]
        assert new["routes_sha256"] == row["routes_sha256"]
        assert float(new["mean_delay_s"]) < row["mean_delay_s"]
        assert all(int(new[k]) == 0 for k in ("full_teleports", "unfinished", "never_inserted"))
    with (folder / "comparison.csv").open(newline="") as stream:
        summary = [r for r in csv.DictReader(stream) if r["group"] == "all180"]
    assert len(summary) == 6
    result = next(r for r in summary if r["policy"] == "hybrid")
    assert int(result["teleports"]) == sum(int(r["teleports"]) for r in hybrid.values())
    assert float(result["mean_delay_s"]) == pytest.approx(
        np.mean([float(r["mean_delay_s"]) for r in hybrid.values()]), abs=.00051)
    with (folder / "events.csv").open(newline="") as stream:
        assert len(list(csv.DictReader(stream))) == sum(int(r["full_teleports"]) for r in hybrid.values())


def test_reject_unpaired_routes(model):
    from compare_dqn import compare, indexed
    row = dict(demand="balanced_01500/seed_0201", routes_sha256="a")
    with pytest.raises(ValueError, match="duplicate"):
        indexed([row, row])
    with pytest.raises(ValueError, match="unpaired routes"):
        compare("sample", {"other": indexed([dict(row, routes_sha256="b")]), "hybrid": indexed([row])})
