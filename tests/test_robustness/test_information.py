"""Regression checks on the open tables. No SUMO or private input required."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_information as a
import audit_xuancheng as audit
import run_resco_information as resco


def test_decision():
    costs = [[0, 10], [10, 0]]
    assert a.information(costs, [0.5, 0.5], np.eye(2)) == 5
    assert a.information(costs, [0.5, 0.5], [[1], [1]]) == 0
    assert a.information(costs, [0.5, 0.5], [[0.9, 0.1], [0.1, 0.9]]) == 4
    with pytest.raises(ValueError):
        a.information(costs, [0.5, 0.5], [[0.1], [1]])
    assert a.crossings([1, -1, 0, -1, 1, 2]) == "0–10, 20, 30–40"


@pytest.mark.parametrize(
    "tier,expected",
    [
        ("low", [24.862, 20.368, 12.704]),
        ("medium", [27.028, 23.845, 13.264]),
        ("high", [25.879, 24.286, 12.017]),
    ],
)
def test_baseline_and_pilot(tier, expected):
    data = a.read(a.ROOT / "r2" / f"runs_{tier}.csv")

    def delays(rows, arm):
        result = {r["seed"]: float(r["mean_delay_s"]) for r in rows if r["arm"] == arm}
        assert len(result) == 576
        return result

    w = delays(data, "webster_informed")
    for q, target in zip([0, 10, 20], expected):
        act = delays(
            data if not q else a.read(a.ROOT / "r2_missed" / f"runs_{q}_{tier}.csv"),
            "actuated",
        )
        assert np.mean([v - act[k] for k, v in w.items()]) == pytest.approx(
            target, abs=0.0005
        )
    info, rows = a.analyse_tier(tier, 2)
    assert len(info) == 9
    assert len(rows) == 24
    assert all(r["pairs"] == 36 and r["paired_lo_s"] <= r["paired_hi_s"] for r in rows)
    assert [{k: str(v) for k, v in r.items()} for r in rows] == [
        r for r in a.read(a.OUT / "surface_2.csv") if r["study"] == tier
    ]
    db, ref = {}, {}
    a.register(db, data[0], "arm", ref)
    with pytest.raises(ValueError):
        a.register(db, data[0], "arm", ref)
    with pytest.raises(ValueError):
        a.register(db, dict(data[0], routes_sha256="bad"), "different", ref)


def test_external():
    assert resco.split([1, 1], 0, 1) == [41, 41]
    assert sum(resco.split([1, 3, 4], 30, -1)) == 81
    rows = a.external()
    assert len(rows) == 48
    assert all(
        r["timed_minus_actuated_s"] > 0
        and r["repair_option_s"] < 2
        and r["timing_option_s"] == 0
        for r in rows
    )


def test_alternates():
    data = a.read(a.OUT / "probes.csv")
    assert len(data) == 84
    assert sum(r["recovery_s"] == "censored" for r in data) == 5
    for seed in {r["seed"] for r in data}:
        part = [r for r in data if r["seed"] == seed]
        assert len({r["routes_sha256"] for r in part}) == 1
        masks = [
            int(r["hidden"])
            for r in part
            if r["mode"] in ("random", "motorcycle", "corrected")
        ]
        assert masks == [round(int(part[0]["scheduled"]) * 0.1)] * 3
        assert all(int(r["hidden_in_cohort"]) <= int(r["hidden"]) for r in part)
        assert all(r["blocked_seconds"] == r["gate_actions"] == "0" for r in part)


def test_departures(tmp_path):
    path = tmp_path / "day.json"
    path.write_text(
        json.dumps(
            [{"startTime": t, "endTime": t, "route": ["p"]} for t in (0, 59, 60, 86400)]
        )
    )
    bins, rejected = audit.histogram(path)
    assert bins[:2] == [2, 1] and rejected == 1
    assert audit.errors([[0] * 1440] * 13, [1] * 1440) == (15, 0)
    path.write_text("[")
    with pytest.raises(ValueError):
        audit.histogram(path)
    rows = a.read(a.OUT / "daily.csv")
    assert len(rows) == 30 and rows[8]["duplicate_of"] == "8"
    assert sum(int(r["departures"]) for r in rows if not r["duplicate_of"]) == 10024481


def test_matched_class_masks():
    rows = a.read(a.OUT / "matched.csv")
    assert len(rows) == 24
    for row in rows:
        if row["mode"] == "base":
            assert float(row["change_s"]) == 0
        else:
            assert int(row["hidden"]) == round(0.1 * int(row["scheduled"]))
            assert int(row["hidden_in_cohort"]) == round(0.1 * int(row["cohort"]))
        assert (
            row["signal_violations"] == row["collisions"] == row["short_all_red"] == "0"
        )


def test_held_out_band():
    costs = np.array([[0, 10]] * 4 + [[10, 0]] * 4)
    assert a.volume_signal(costs, [0.5] * 4 + [1.5] * 4, 0) == (5, 5)
    assert a.volume_signal(costs, [1] * 8, 0) == (0, 0)
    for row in a.read(a.OUT / "information.csv"):
        for pct in a.ERRORS:
            assert (
                0
                <= float(row[f"band_evsi_{pct}_s"])
                <= float(row["draw_family_evpi_s"])
            )


def test_full_design():
    table = a.read(a.OUT / "surface_32.csv")
    assert len(table) == 120
    for tier in ("low", "medium", "high"):
        info, surface = a.analyse_tier(tier, 32)
        for name, actual, expected in [
            ("study", surface, table),
            ("tier", info, a.read(a.OUT / "information.csv")),
        ]:
            assert [{k: str(v) for k, v in r.items()} for r in actual] == [
                r for r in expected if r[name] == tier
            ]
        runs = a.read(a.OUT / f"runs_{tier}_32.csv")
        assert [r for r in runs if int(r["draw"]) < 2] == a.read(
            a.OUT / f"runs_{tier}_2.csv"
        )
        for row in runs:
            assert int(row["cohort"]) == sum(
                int(row[k]) for k in ("finished", "unfinished", "never_inserted")
            )
    assert [{k: str(v) for k, v in r.items()} for r in a.external()] == table[72:]
