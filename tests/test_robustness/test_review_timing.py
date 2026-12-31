"""Check the timing contrasts, block separation, detector-prior sensitivity and plan guards."""
from collections import Counter
from pathlib import Path
from statistics import fmean
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_timing as timing


@pytest.fixture(scope="module")
def study():
    return timing.verify()


def test_plan_and_schedule_checks(study):
    rows, _ = study
    assert len(rows) == 4*1728
    assert all(r[-1] == 0 for r in rows if r[-2] == 0)
    assert Counter(abs(r[4]) for r in rows if not r[-2]) == {10: 34, 20: 25, 30: 22}
    for e, expected in [(0, 11.75869), (10, 0.1921), (20, 2.2017), (30, 7.0451)]:
        assert fmean(r[-1] for r in rows if abs(r[4]) == e) == pytest.approx(expected, abs=0.00006)
    for sign, expected in [(-30, 15.8245), (30, -1.7344)]:
        subset = [r[-1] for r in rows if r[4] == sign]
        assert len(subset) == 864
        assert fmean(subset) == pytest.approx(expected, abs=0.00006)


def test_direction_and_block_means(study):
    rows, _ = study
    for e, expected in [(10, [-0.004, 0.388]), (20, [1.941, 2.462]), (30, [7.175, 6.915])]:
        assert [round(fmean(r[-1] for r in rows if abs(r[4]) == e and r[3]//16 == b), 3)
                for b in (0, 1)] == expected
    assert [round(fmean(r[-1] for r in rows if abs(r[4]) == 30 and r[1] == p), 2)
            for p in timing.PATTERNS] == [7.77, 1.00, 12.36]


def test_detector_labels(study):
    _, labels = study
    assert len(labels) == 24
    assert all(blind == "A" and use == (0, 10, 20) and saving == 0
               for _, _, _, top, blind, use, saving in labels if top == 20)
    for arm, expected in [("N", [10.88, 17.06, 14.06]), ("W0", [9.41, 10.69, 10.36])]:
        assert [round(fmean(row[-1] for row in labels
                            if row[0] == t and row[1] == arm and row[3] == 50), 2)
                for t in timing.TIERS] == expected


def test_held_costs_do_not_choose_policy():
    data = {a: np.array(v)[:, None] for a, v in
            {"N": [10, 10], "A0": [3, 12], "A10": [20, 1]}.items()}
    # Train on the second row. Blind uses actuation, informed switches to timing
    # at zero loss and incurs 7 seconds more on the first row, half the time.
    assert timing.detector_value(data, np.array([0, 1]), "N", 0, (0, 10)) == (
        "A", (10,), -3.5)


def test_design_mismatch_and_unchanged_program(monkeypatch):
    original = timing.read

    def source(name):
        records = original(timing.FILE)
        records[0][name] = "bad" if name == "pair_sha256" else records[0]["W0"]
        return records

    for column, message in (("pair_sha256", "unpaired design"), ("W10", "changed delay")):
        monkeypatch.setattr(timing, "read", lambda path, field=column:
                            source(field) if path == timing.FILE else original(path))
        with pytest.raises(ValueError, match=message):
            timing.verify()


@pytest.mark.parametrize("program", [
    "6/7/8|6/7/8/9|6/6|6/6/5/6", "6/7/8|6/7/8/9|90/6|6/6/6/6", "6/7",
])
def test_infeasible_plan(program):
    with pytest.raises(ValueError, match="invalid green"):
        timing.decode(program)
