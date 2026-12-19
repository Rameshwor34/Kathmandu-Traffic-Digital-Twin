from itertools import product

import pytest

from traffic_twin.study import METRICS, SEEDS
from traffic_twin.study_stats import analyse, holm, signed_rank, tau_b


def test_exact_signed_rank():
    assert signed_rank([0] * 12) == 1
    assert signed_rank([1] * 12) == 2 / 4096
    assert signed_rank([-1, 2, 3, 0]) == 0.5
    # Magnitudes 1,1,2,3 have ranks 1.5,1.5,3,4. Both tails include ties.
    for signs in product([-1, 1], repeat=4):
        observed = abs(sum(a*b for a, b in zip(signs, [1.5, 1.5, 3, 4])))
        count = sum(abs(sum(a*b for a, b in zip(s, [1.5, 1.5, 3, 4]))) >= observed
                    for s in product([-1, 1], repeat=4))
        assert signed_rank([a*b for a, b in zip(signs, [1, 1, 2, 3])]) == count / 16


def test_holm_keeps_order_and_monotonicity():
    assert holm([0.03, 0.01, 0.9, 0.031]) == pytest.approx([0.09, 0.04, 0.9, 0.09])
    assert holm([0.6, 0.7]) == [1, 1]


def test_tau_ties():
    assert tau_b([1, 2, 3], [3, 2, 1]) == -1
    assert tau_b([1, 1, 3], [1, 2, 2]) == 0.5
    assert tau_b([1, 1], [1, 2]) is None


def test_paired_resampling_and_separate_families():
    rows = [dict(controller=name, pattern="test", level_veh_h=level, seed=seed,
                 **{m: seed + i for m in METRICS}, load_growth=1.26 if i == 1 else 1.25,
                 teleports=0, collisions=0, unfinished=0, never_inserted=0, cohort=1,
                 signal_violations=0, short_all_red=0)
            for level, (i, name), seed in product([1000, 2000], enumerate("abcde"), SEEDS)]
    result = analyse(rows)
    assert result == analyse(rows[::-1])
    assert len(result["comparisons"]) == 80
    test = result["comparisons"][0]
    assert test["mean"] == test["low"] == test["high"] == -1
    assert test["p_holm"] == 40 * 2 / 4096
    assert test["growing"]
    assert result["summary"][0]["growing_seeds"] == 0
    assert result["summary"][15]["rank"] == 5
    assert result["stability"][0]["tau_b"] == 1
