"""Portable checks of the study tables and safety decisions, without libsumo."""
import csv
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "research/results/movement"


def table(name):
    with (REPORT / name).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def test_fixed_actions_and_q_margin(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from movement_dqn import action_mask
    state = [0.2, 0.4, 0, 0, 0, 0, 0, 0]
    assert action_mask(state) == 1
    state[2] = 1
    assert action_mask(state) == -1
    state[1] = 0
    assert action_mask(state) == 0
    state[7] = 1
    assert action_mask(state) == 1
    state[7], state[5] = .3, 1
    assert action_mask(state) == 1


def test_final_experiment_integrity():
    main, fresh = table("final_runs.csv"), table("fresh.csv")
    assert len(main) == 360 and len(fresh) == 48
    routes = {}
    for records, seeds, count in [(main, range(201, 213), 180), (fresh, range(301, 305), 12)]:
        keys = {(r["policy"], r["demand"]) for r in records}
        assert len(keys) == len(records)
        assert all(n == count for n in Counter(r["policy"] for r in records).values())
        for r in records:
            assert int(r["demand"][-4:]) in seeds
            assert routes.setdefault(r["demand"], r["routes_sha256"]) == r["routes_sha256"]
            assert int(r["cohort"]) == sum(int(r[k]) for k in ("finished", "unfinished", "never_inserted"))
            assert int(r["full_teleports"]) >= int(r["teleports"])
    events = table("final_events.csv")
    for p in ("bounded", "deadline"):
        rows = [r for r in main+fresh if r["policy"] == p]
        for field, subset in [("full_teleports", events), ("teleports", [e for e in events if int(e["measured"])])]:
            by_demand = Counter(e["demand"] for e in subset if e["policy"] == p)
            assert all(by_demand[r["demand"]] == int(r[field]) for r in rows)
        for label, cases in (("all", main), ("fresh", fresh)):
            sample = [r for r in cases if r["policy"] == p]
            name = "hybrid" if p == "bounded" else p
            result = next(r for r in table("final.csv") if r["group"] == label and r["policy"] == name)
            assert float(result["mean_delay_s"]) == pytest.approx(
                sum(float(r["mean_delay_s"]) for r in sample)/len(sample), abs=.00051)
            assert int(result["teleports"]) == sum(int(r["teleports"]) for r in sample)
