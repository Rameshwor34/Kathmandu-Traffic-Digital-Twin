"""Challenge schedule identity, sign assignment, shared actions and paired residual costs."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_signed_volume as study


@pytest.mark.parametrize(("file", "key", "value", "failure"), [
    ("signed_runs.csv", "volume_error_pct", "-30", "sign assignment"),
    ("signed_runs.csv", "routes_sha256", "00"*32, "route mismatch"),
    ("signed_runs.csv", "never_inserted", "5000", "scheduled"),
    ("signed_runs.csv", "mean_delay_s", "nan", "invalid run"),
    ("signed_replay.csv", "mean_delay_s", "999", "pilot mismatch"),
    ("runs_low.csv", "routes_sha256", "00"*32, "timing design"),
])
def test_reject_damaged_run(monkeypatch, file, key, value, failure):
    original = study.read

    def change(path):
        rows = original(path)
        if path.name == file:
            row = (next(r for r in rows if r["arm"] == "webster_informed")
                   if file == "runs_low.csv" else rows[0])
            row[key] = value
        return rows

    monkeypatch.setattr(study, "read", change)
    with pytest.raises(ValueError, match=failure):
        study.load()


def test_reject_duplicate():
    row = dict(tier="medium", pattern="balanced", level_veh_h="1500", draw="0", replicate="1")
    with pytest.raises(ValueError, match="duplicate"):
        study.index([row, row])


def test_bounds_share_program_costs():
    a = dict(cohort=10, finished=5, mean_delay_s=55)
    b = dict(cohort=10, finished=8, mean_delay_s=25)
    panel = [(0, {-30: a, 30: b}, {"W-30": "p", "W30": "q"}),
             (1, {-30: a, 30: a}, {"W-30": "p", "W30": "p"})]
    values = study.estimate(panel, -30, 30)
    assert values["mean_s"] == 15
    assert values["lo_300"] == pytest.approx(-15)
    assert values["hi_300"] == pytest.approx(90)
    assert values["same_program"] == 1


def test_matched_study():
    panel, tables = study.verify()
    assert len(panel) == 216
    assert len(tables) == 36
    for group in {r["group"] for r in tables}:
        direct, under, over = [r for r in tables if r["group"] == group]
        assert abs(direct["mean_s"] - under["mean_s"] + over["mean_s"]) <= 0.0000011
        for row in (direct, under, over):
            assert row["first_lower"] + row["first_higher"] + row["equal"] == row["pairs"]
            assert row["lo_1200"] <= row["lo_300"] <= row["mean_s"]
            assert row["hi_1200"] >= row["hi_300"] >= row["mean_s"]


def test_signed_comparison_claims():
    panel, rows = study.verify()
    pooled, negative, positive = rows[:3]
    assert [round(x["mean_s"], 2) for x in rows[:3]] == [14.92, 12.20, -2.72]
    assert (pooled["first_higher"], pooled["first_lower"]) == (149, 67)
    assert (round(pooled["lo_1200"], 2), round(pooled["hi_1200"], 2)) == (3.47, 26.49)
    for contrast in (negative, positive):
        assert contrast["lo_1200"] < 0 < contrast["hi_1200"]
    assert positive["same_program"] == positive["equal"] == 6
    assert [round(r["mean_s"], 2) for r in rows
            if r["group"].startswith("block_") and r["second"] == 30] == [15.43, 14.40]
    moves, totals = study.digest(panel)
    assert moves["better", "better"] == 33 and moves["worse", "worse"] == 68
    assert all(m["cohort"] == 219395 and m["collisions"] == m["signal_violations"] == 0
               for m in totals.values())
    assert [m["teleports"] for m in totals.values()] == [34, 61, 34]
