"""Independent small panels and recorded study contrasts."""
import itertools
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import referee_bounds as audit


def test_exhaustive_corners():
    rng = np.random.default_rng(1234)
    for _ in range(6):
        low = rng.integers(1, 20, (2, 2, 3))
        high = low + rng.integers(0, 9, low.shape)
        keys = np.array(list(itertools.product((0, 1), repeat=low.size)))
        x = np.where(keys.reshape(-1, *low.shape), high, low)
        m = (x-x.min(axis=-1, keepdims=True)).mean(axis=2).max(axis=1)
        for a in range(3):
            for b, (joint, separate) in audit.gaps(low, high, a).items():
                assert joint == np.max(m[:, a]-m[:, b])
                assert separate == m[:, a].max()-m[:, b].min()


def test_common_reference_is_essential():
    # The only uncertainty is a third controller, which sets the reference.
    gap = audit.gaps(np.array([[[5, 7, 0]]]), np.array([[[5, 7, 9]]]), 0)
    assert gap[1] == (-2, 3)


def test_published_comparisons():
    tables = audit.generate()
    bounds = tables["separation.csv"]
    assert len(bounds) == 108
    changes = [r for r in bounds if r["common_strict"] != r["separate_strict"]]
    assert [(r["tier"], r["loss_pct"], r["block"], r["cap_s"], r["common_s"], r["separate_s"])
            for r in changes] == [("medium", 10, 0, 1200, -0.861815, 5.668456),
                                  ("high", 20, 2, 300, -4.290024, 0.161822)]
    decisions = tables["mean_control.csv"]
    assert len(decisions) == 18
    diff, = [r for r in decisions if r["mean_choice"] != r["regret_choice"]]
    assert (diff["tier"], diff["loss_pct"], diff["block"]) == ("high", 20, 1)
    assert diff["held_regret_by_mean_s"] - diff["held_regret_by_regret_s"] == pytest.approx(15.766812)
    audit.verify()

def test_confirmation_signs():
    cells = audit.signs()
    assert len(cells) == 6 and all(c["tied"] == 0 for c in cells)
    assert [r["lower"] for r in cells] == [18, 20, 17, 18, 14, 18]
    assert [round(r["holm_p"], 6) for r in cells] == [
        0.002012, 0.000011, 0.005154, 0.002012, 0.115318, 0.002012]
