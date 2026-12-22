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


def test_overload_variants_are_paired_and_reconciled():
    runs = table("overload_runs.csv")
    events = table("overload_events.csv")
    totals = Counter((e["policy"], e["demand"]) for e in events)
    # SUMO timestamps the start of the step, TraCI observes its end.
    for e in events:
        t = float(e["time_s"])
        assert 0 <= t < 3600
        assert int(e["measured"]) == int(600 <= t < 2400)
    measured = Counter((e["policy"], e["demand"]) for e in events
                       if 600 <= float(e["time_s"]) < 2400)
    baseline = {r["demand"]: r["routes_sha256"]
                for r in table("final_runs.csv") + table("fresh.csv")
                if r["policy"] == "bounded" and "_03000/" in r["demand"]}
    assert len(baseline) == 48
    expected = {(p, d) for p in ("fallback", "relief", "longer", "feeder", "reserve", "late", "split")
                for d in baseline}
    assert len(runs) == len(expected)
    assert set(totals) <= expected
    for row in runs:
        key = row["policy"], row["demand"]
        expected.remove(key)
        assert row["routes_sha256"] == baseline[row["demand"]]
        assert int(row["full_teleports"]) == totals[key]
        assert int(row["teleports"]) == measured[key]
        assert int(row["collisions"]) == 0
    for summary in table("overload.csv"):
        if summary["policy"] == "hybrid":
            continue
        subset = [r for r in runs if r["policy"] == summary["policy"]
                  and (int(r["demand"][-4:]) < 300) == (summary["group"] == "original")]
        assert len(subset) == int(summary["n"])
        for metric in ("teleports", "full_teleports", "unfinished", "never_inserted"):
            assert sum(int(r[metric]) for r in subset) == int(summary[metric])


def test_scheduled_comparison(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from movement_fallback import make_controller
    from unittest.mock import sentinel
    for level in (1000, 1500, 2000, 2500, 3000):
        policy = make_controller(sentinel.context, level)
        assert policy.mode == ("fallback" if level == 3000 else "bounded")
        assert hasattr(policy, "net") == (level < 3000)
    with pytest.raises(ValueError):
        make_controller(sentinel.context, 3500)
    rows = [r for r in table("final_runs.csv")
            if r["policy"] == "bounded" and "_03000/" not in r["demand"]]
    rows += [r for r in table("overload_runs.csv")
             if r["policy"] == "fallback" and int(r["demand"][-4:]) < 300]
    summary = next(r for r in table("scheduled.csv") if r["policy"] == "hybrid")
    assert len(rows) == len({r["demand"] for r in rows}) == int(summary["n"]) == 180
    assert sum(int(r["teleports"]) for r in rows) == int(summary["teleports"])
    assert sum(float(r["mean_delay_s"]) for r in rows) / 180 == pytest.approx(
        float(summary["mean_delay_s"]), abs=.00051)


def test_fallback_trace_matches_measured_windows_and_downstream_counts():
    events = [r for r in table("overload_events.csv")
              if r["policy"] == "fallback" and r["measured"] == "1"]
    trace = table("fallback_trace.csv")
    assert len(trace) == 600
    assert len(events) == 2
    for event in events:
        rows = [r for r in trace if r["demand"] == event["demand"]]
        end = int(float(event["time_s"]))
        assert [int(r["time_s"]) for r in rows] == list(range(end - 299, end + 1))
        assert [float(r["waiting_s"]) for r in rows] == list(range(1, 301))
        assert all(r["vehicle"] == event["vehicle"] and r["lane"] == event["lane"] for r in rows)
        assert all(0 <= int(r["receiving_halted"]) <= int(r["receiving_vehicles"]) for r in rows)
        if event["reason"] == "yield":
            assert {r["receiving_lane"] for r in rows} == {"165226102#1_0"}
            assert Counter(r["link_24"] for r in rows) == {"G": 24, "g": 29, "r": 238, "y": 9}
            assert all(int(r["receiving_halted"]) for r in rows if r["link_24"] in ("g", "G"))
            assert sum(int(r["receiving_halted"]) > 0 for r in rows) == 248
        else:
            assert event["reason"] == "jam"
            assert {r["receiving_lane"] for r in rows} == {"171215516#1_1"}
            assert all(r["link_24"] == "" and int(r["receiving_halted"]) > 0 for r in rows)
            assert sum(r["receiving_halted"] == r["receiving_vehicles"] for r in rows) == 259
