"""Adversarial checks for the manuscript's secondary analyses. No private inputs."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_decisions as review


@pytest.fixture(scope="module")
def tables():
    return review.audit()[1]


def test_equal_frequencies_and_split_wins():
    # A tied draw contributes half to each. Neither order nor ties choose a winner.
    result = review.leadership(np.array([[1, 2], [2, 1], [3, 3]]))
    assert result["leader"] == "fixed_time|coordinated"
    assert result["wins"] == 1.5
    assert review.lower(15, 16) < 0.80 < review.lower(16, 16)
    assert review.lower(30, 32) < 0.80 < review.lower(31, 32)


def test_check_blocks_separately(tables):
    rows = [r for r in tables["leaders"] if r["network"] == "mapped"]
    assert len(rows) == 27
    assert [r["leader"] for r in rows if "|" in r["leader"]] == [
        "actuated|max_pressure"
    ]
    passes = [r for r in rows if r["robust"]]
    assert len(passes) == 3
    assert all((r["first_wins"], r["second_wins"]) == (15, 16) for r in passes)
    mid = [
        r["minimax"]
        for r in tables["risk"]
        if r["tier"] == "medium" and r["miss_pct"] == 20
    ]
    assert mid == ["max_pressure", "actuated", "actuated", "max_pressure"]
    assert all(r["minimax"] == "actuated" for r in tables["risk"] if r["miss_pct"] < 20)


def test_aggregation_changes_two_signs(tables):
    from analyse_information import OUT, read

    grid = read(OUT / "surface_32.csv")[:72]
    for r, g in zip(tables["weighting"], grid, strict=True):
        assert (r["tier"], r["miss_pct"], r["forecast_error_pct"]) == (
            g["study"],
            int(g["miss_pct"]),
            int(g["forecast_error_pct"]),
        )
        assert r["run_mean_gap_s"] == pytest.approx(
            float(g["timed_minus_actuated_s"]), abs=0.000051
        )
    assert (
        sum(
            r["run_mean_gap_s"] * r["cohort_weighted_gap_s"] < 0
            for r in tables["weighting"]
        )
        == 2
    )
    assert [
        r["timing_lower_cases"]
        for r in tables["weighting"]
        if r["miss_pct"] == 30 and r["forecast_error_pct"] == 0
    ] == [5, 5, 6]
    assert (
        min(
            v
            for r in tables["gaps"]
            for k, v in r.items()
            if k.startswith("gap_vs_restored")
        )
        > 4.55
    )


def test_incomplete_and_conversion(tables):
    a, b = tables["completion"]
    assert a["cohort"] == b["cohort"] == 199701
    assert (a["incomplete"], b["incomplete"]) == (5234, 5727)
    assert a["weighted_delay_s"] - b["weighted_delay_s"] == pytest.approx(-0.779511)
    assert [x["above_1_5"] for x in tables["capacity"]] == [5, 1, 0, 0]
    equal = [
        r["both_holdout_s"] for r in tables["block_value"] if r["imagery_weight"] == 0.5
    ]
    assert np.mean(equal) == pytest.approx(0.238117, abs=0.000001)


def test_rebuild_from_committed_inputs():
    review.generate()
