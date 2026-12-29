"""Offline decision and accounting checks for the follow-up study."""
import csv
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_clearance as study


def test_held_out_choices_cannot_use_other_block():
    x = np.array([[[8., 4.], [5., 7.], [1., 2.], [1., 20.]]])
    table = list(study.decision_table("test", ("A", "B"), x, 1))
    block1 = [r for r in table if r["block"] == 1]
    assert all(r["best_wins"] for r in block1)
    assert [r["arm"] for r in block1 if r["best_max_regret_s"]] == ["B"]
    assert block1[1]["held_max_regret_s"] == 10
    assert [r["held_reduction_s"] for r in study.reductions(table) if r["train"] == 1] == [-10, 0]


def test_tipping_cap_and_uncensored_limit():
    lo = np.array([[[3., 8.]]])
    frac = np.array([[[0.25, 0.5]]])
    assert study.crossing(lo, frac, 0, 0) == 20
    assert study.crossing(lo, frac, 0, 2) == 28
    assert study.crossing(lo, frac * 0, 0, 0) == ">3600"


def test_cost_aggregation_is_by_replicate_not_vehicle():
    # One small run contributes one missing trip out of two, the other none out of 100.
    data = np.zeros((1, 2, 2, 5, 4))
    data[..., 0] = 9
    data[..., 2] = 9
    data[0, 0, 0, 0] = 9, 0.5, 159, 0
    d, b, z, t = [], [], [], []
    from collections import defaultdict

    study.summarize("test", data, study.ARMS, defaultdict(list, {"fixed_time": [300]}), d, b, z, t)
    assert z[0]["cells_gt_300"] == 0 and z[0]["border_300"] == 1
    assert z[0]["trips_gt_300"] == 0
    assert next(row for row in d if row["block"] == 0 and row["horizon"] == 7200)["mean_delay_s"] == 46.5


@pytest.fixture
def cologne():
    chosen, _ = study.dev(list(study.read(study.OUT / "development.csv")))
    return list(study.read(study.OUT / "cologne.csv")), chosen


@pytest.mark.parametrize("field,value", [
    ("routes_sha256", "f" * 64), ("replicate", "1"), ("volume", "1.4"),
    ("candidate", "99"), ("finished", "-1"), ("end_mean_delay_s", "0.001"),
])
def test_invalid_panels_are_rejected(cologne, field, value):
    rows, chosen = cologne
    rows[0][field] = value
    with pytest.raises(ValueError):
        study.assemble("c8", rows, chosen)


def test_tuning_and_blocks(cologne):
    rows, chosen = cologne
    panel = study.assemble("c8", rows, chosen)
    assert panel.shape == (3, 16, 2, 6, 4)
    assert chosen == dict(actuated=2, coordinated=1, fixed_time=1, max_pressure=2, webster=0, adaptive=2)
    assert (panel[..., 3] == 0).all()
    with pytest.raises(ValueError):
        study.assemble("c8", rows[:-1], chosen)
    with pytest.raises(ValueError):
        study.assemble("c8", rows + [rows[0]], chosen)


def test_malformed_trip_records(tmp_path):
    r = dict(key="test", cohort=2, end_cohort=2, unfinished=1, never_inserted=0,
             end_unfinished=0, end_never_inserted=0, mean_delay_s=4, end_mean_delay_s=5,
             end_stop_s=3850, arm="A")
    path = tmp_path / "trips.csv"
    header = "key,vehicle,initial,final,extra_s\n"
    item = "test,A,unfinished,finished,2\n"
    path.write_text(header + item)
    assert study.tails([r], path)["A"] == [2]
    for invalid in ("", item + item, item.replace(",2", ",3"), item.replace(",2", ",-2"),
                    item.replace(",finished", ",outside")):
        path.write_text(header + invalid)
        with pytest.raises(ValueError):
            study.tails([r], path)


def test_published_tables_and_primary_transfer():
    study.main()
    with (study.OUT / "decisions.csv").open() as f:
        rows = list(csv.DictReader(f))
    c = [r for r in rows if r["city"] == "c8" and r["horizon"] == "3600"
         and r["families"] == "5" and r["best_max_regret_s"] == "1"]
    assert [(r["arm"], float(r["wins"])) for r in c] == [
        ("actuated", 47), ("actuated", 23), ("actuated", 24)]
    with (study.OUT / "bounds.csv").open() as f:
        gaps = [round(float(r["gap_s"]), 2) for r in csv.DictReader(f)
                if r["city"] == "kt" and r["horizon"] == "3600"]
    assert gaps == [-31.95, -20.11, 18.85, 109.36]


def test_independent_integer_aggregation_of_reported_choices():
    """Rebuild every comparison using integer paired totals, without the array scoring code."""
    from collections import Counter, defaultdict
    from fractions import Fraction

    reference = {(r["city"], int(r["horizon"]), int(r["families"]), int(r["block"]), r["arm"]): r
                 for r in study.read(study.OUT / "decisions.csv")}
    longer = {(r["seed"], r["arm"]): r for r in study.read(study.OUT / "kathmandu.csv")}
    for city, source, arms, half in (("kt", study.R2, study.ARMS, 16),
                                     ("c8", study.OUT / "cologne.csv", study.EXTERNAL, 8)):
        rows = list(study.read(source))
        for horizon in [3600, 7200]:
            for n in range(5, len(arms) + 1):
                paired = defaultdict(Counter)
                for r in rows:
                    arm = r["arm"]
                    if arm not in arms[:n]:
                        continue
                    case = (r["pattern"], r["level_veh_h"]) if city == "kt" else r["level"]
                    tail = longer.get((r["seed"], arm), r)
                    x = r["mean_delay_s"] if horizon == 3600 else tail.get("end_mean_delay_s", r["mean_delay_s"])
                    paired[case, int(r["draw"])][arm] += int(1000 * Fraction(x))
                for b in (0, 1, 2):
                    wins, delay, regret = Counter(), Counter(), defaultdict(Counter)
                    for (case, d), costs in paired.items():
                        if b and d // half + 1 != b:
                            continue
                        best = min(costs.values())
                        ntied = sum(cost == best for cost in costs.values())
                        for arm, cost in costs.items():
                            if cost == best:
                                wins[arm] += Fraction(1, ntied)
                            delay[arm] += cost
                            regret[case][arm] += cost - best
                    draws = half if b else 2 * half
                    for arm in arms[:n]:
                        row = reference.pop((city, horizon, n, b, arm))
                        m = max(values[arm] for values in regret.values()) / (2000 * draws)
                        avg = delay[arm] / (2000 * draws * len(regret))
                        for value, field in ((float(wins[arm]), "wins"), (m, "max_regret_s"),
                                             (avg, "mean_delay_s")):
                            assert abs(value - float(row[field])) < 0.000000501
    assert not reference


def test_uncapped_clipping_against_exhaustive_large_costs():
    import itertools

    x = np.array([[[4., 0., 9.], [5., 12., 2.]], [[1., 8., 0.], [3., 0., 10.]]])
    p = np.array([[[0., 1., 0.], [0., 0., 1.]], [[0., 0., 1.], [0., 1., 0.]]])
    table = list(study.uncapped(x, p, ("A", "B", "C"), "test", 1))
    results = []
    for extra in itertools.product([0., 1., 5., 100000.], repeat=4):
        y = x.copy()
        y[p > 0] += extra
        results.append((y - y.min(axis=2, keepdims=True)).mean(axis=1).max(axis=0))
    for r in table:
        if r["block"] == 0:
            assert r["choice"] == "A"
            b = ("A", "B", "C").index(r["rival"])
            assert r["sharp_gap_s"] == pytest.approx(max(t[0] - t[b] for t in results))
    assert len([r for r in table if not r["block"]]) == 2
    assert not list(study.uncapped(x, np.ones_like(p), ("A", "B", "C"), "test", 1))


def test_ledger_and_uncapped_kathmandu():
    rows = [r for r in study.read(study.OUT / "uncapped.csv") if r["city"] == "kt"]
    assert len(rows) == 12
    assert all(r["horizon"] == "7200" and float(r["rival_floor_s"]) > float(r["choice_ceiling_s"])
               for r in rows)
    assert max(float(r["sharp_gap_s"]) for r in rows if r["block"] == "0") == -38.290922
    assert [r["claim_id"] for r in study.read(study.OUT / "claims.csv")] == [
        f"H{i:02d}" for i in range(1, 8)]
