"""Checks of individual-job certificates and early detection of inevitable abstention."""
from itertools import product
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_disclosure as audit


@pytest.fixture(scope="module")
def panels():
    return dict(audit.panels())


def test_archive_reproduction_and_batch_accounting(panels):
    audit.verify()
    old = {(int(r["interval"]), int(r["block"])): r
           for r in audit.read("challenge/allocation") if r["families"] == "5"
           and r["timeout"] == "300" and r["order"] == "regret"}
    fresh = {int(r["block"]): r for r in audit.read("prospective/allocation") if r["order"] == "regret"}
    for name, z in panels.items():
        for b, piece in enumerate([z, *np.split(z, 2, axis=1)]):
            expected = fresh[b] if name == "fresh30" else old[int(name[-2:]), b]
            keys = audit.replay(piece, "batch")
            assert len(keys) == int(expected["jobs"])
            assert sum(piece[k][5] for k in keys) == int(expected["replay_steps"])
            assert piece[..., 5].sum() == int(expected["all_steps"])


def test_exact_gap_against_direct_completions():
    # A is complete, all other unfinished choices can be clipped at the
    # lowest completed cost in the draw. Enumerate every integer assignment.
    x = np.zeros((2, 1, 2, 3, 2), dtype=np.int64)
    x[:, 0, 0, :, 0] = [[4, 5, 3], [2, 5, 5]]
    x[0, 0, 0, 2, 1] = 1
    x[1, 0, 0, 1, 1] = 1
    _, a, gap = audit.decision(x)
    assert a == 0
    attained = []
    for u, v in product(range(3, 10), range(5, 10)):
        panel = np.array([[4, 5, u], [2, v, 5]])
        scores = (panel-panel.min(1, keepdims=True)).max(0)
        attained.append(scores[a]-min(scores[1:]))
    assert gap == max(attained) < 0
    x[0, 0, 0, a, 1] = 1
    assert np.isinf(audit.decision(x)[2])


def test_unseen_fields_cannot_change_the_decision(panels):
    for z in panels.values():
        for rule in ("fraction", "screen"):
            keys = audit.replay(z, rule)
            hidden = z[..., 1] > 0
            for key in keys:
                hidden[key] = False
            changed = z.copy()
            changed[..., 2][hidden] += 1_000_000
            changed[..., 3][hidden] = 0
            changed[..., 5][hidden] = 7200
            assert audit.replay(changed, rule) == keys


def test_minimum_certificate_and_early_abstention(panels):
    for name, seed in (("original30", 1118), ("original20", 1117)):
        z = panels[name]
        rows = {r["rule"]: r for r in audit.report(name, 0, z)}
        assert rows["required"]["jobs"] == 53
        assert rows["required"]["P_s"] < rows["required"]["A_s"]
        assert rows["witness"]["jobs"] == 54 and rows["witness"]["last_seed"] == seed
        assert rows["witness"]["gap_s"] < 0
    z = panels["fresh30"]
    keys = audit.replay(z, "screen")
    assert len(keys) == 5 and sum(z[k][5] for k in keys) == 36000
    assert {k[-1] for k in keys if z[k][3] > 0} == set(range(5))
    assert np.isinf(audit.decision(z[..., 2:4])[2])


def test_screen_must_revisit_deferred_rivals(panels):
    z = np.split(panels["original30"], 2, axis=1)[1]
    keys = audit.replay(z, "screen")
    # One permanently open pressure job prevents P winning, but the other
    # delayed pressure outcomes can still change whether A is certifiable.
    assert len(keys) == 32 and len(audit.replay(z, "fraction")) == 29
    assert any(z[k][3] and k[-1] == 3 for k in keys[:-1])
    assert keys[-1][-1] == 3
