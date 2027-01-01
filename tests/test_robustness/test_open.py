"""Open-question study: detector loss, count errors, the stopping rule and the statistics."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_open as a  # noqa: E402


def test_holm_orders_and_caps():
    tests = {k: dict(p=p, mean_s=5.0, interval_s=[1, 9]) for k, p in (("x", .01), ("y", .04), ("z", .5))}
    a.holm(tests)
    assert [tests[k]["p_holm"] for k in "xyz"] == [.03, .08, .5]
    assert [tests[k]["useful"] for k in "xyz"] == [True, False, False]


def test_compare_is_paired_and_signed():
    x = np.arange(144.0).reshape(9, 16)
    out = a.compare(x + 3, x)
    assert out["mean_s"] == 3 and out["interval_s"] == [3, 3] and out["p"] < .001


def test_wealth_is_a_martingale_under_a_fair_coin():
    for n in range(1, 7):
        every = [[1 if i >> j & 1 else -1 for j in range(n)] for i in range(2 ** n)]
        assert np.mean([a.wealth(w)[-1] for w in every]) == pytest.approx(1)


def test_betting_keeps_its_false_alarm_rate():
    out = a.stopping()
    assert out["false_alarm_betting"] <= .05 < out["false_alarm_repeated_test"]


def test_auc_counts_ordered_pairs():
    assert a.auc(np.array([1., 2, 3, 4]), np.array([False, True, False, True])) == .75


def test_logistic_recovers_the_sign():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(400, 2))
    y = rng.random(400) < 1 / (1 + np.exp(-2 * x[:, 0]))
    w = a.logistic(x, y)
    assert w[1] > 1 and abs(w[2]) < .5


def harness():
    pytest.importorskip("libsumo")
    import run_open
    return run_open


def test_motorcycle_loss_hides_the_same_number():
    ro = harness()
    rows = [(f"v{i}", "motorcycle" if i % 2 else "bus", 0.0) for i in range(20000)]
    some, bikes = ro.hidden_set(rows, "random_20", 5), ro.hidden_set(rows, "motorcycle_20", 5)
    assert abs(len(some) - 4000) < 200 and abs(len(bikes) - 4000) < 200
    kinds = {v: k for v, k, _ in rows}
    assert {kinds[v] for v in bikes} == {"motorcycle"}
    few = [(f"v{i}", "motorcycle" if i < 10 else "bus", 0.0) for i in range(100)]
    assert len(ro.hidden_set(few, "motorcycle_20", 5)) == 10


def test_more_days_shrink_the_count_error():
    ro = harness()
    model = dict(common_sd=.0526, own_sd=.135)
    spread = [np.std([np.log(x) for s in range(300) for x in ro.daily(s, 10, model, d)[0]]) for d in (1, 2, 5)]
    assert spread[0] == pytest.approx(.145, abs=.01) and spread[1] == pytest.approx(.145 / 2 ** .5, abs=.01)
    assert spread[2] < .075
    one, shared, own = ro.daily(3, 4, model, 1)
    assert one == pytest.approx([shared * x for x in own])


def test_outage_blocks_last_five_minutes_and_hit_the_rate():
    harness()
    import open_controllers as oc
    first = oc.dark("e", 300, .4, 1)
    assert all(oc.dark("e", t, .4, 1) == first for t in range(300, 600))
    hits = np.mean([oc.dark(f"e{i}", 300 * j, .4, 1) for i in range(100) for j in range(50)])
    assert hits == pytest.approx(.4, abs=.03)


def test_recovery_needs_a_whole_minute():
    ro = harness()
    base, other = [10] * 400, [30] * 250 + [10] * 150
    assert ro.recovery(base, other, 200) == pytest.approx(44, abs=8)
    assert ro.recovery(base, [30] * 400, 200) == ""


def test_twins_keep_every_vehicle():
    ro = harness()
    text = '<routes><vType id="bus" length="9"/><vehicle id="a" type="bus"/><vehicle id="b" type="bus"/></routes>'
    out = ro.with_twins(text, {"b"})
    assert 'id="bus_unseen"' in out and 'id="a" type="bus"' in out and 'id="b" type="bus_unseen"' in out
