"""Regression gates for the paired vehicle and pedestrian cases."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_turn_audit import DATA, compare, read


def test_pairs():
    rows = read(DATA/"turns.csv")
    stats, n, delay, worst = compare(rows)
    assert stats == {"False": (48, 0), "True": (0, 0)}
    assert (n, delay, worst) == (600, .1334, .72)
    with pytest.raises(ValueError, match="Incomplete"):
        compare(rows[1:])
    with pytest.raises(ValueError, match="duplicate"):
        compare(rows+[rows[-1]])
    rows[-1]["hit"] = "True"
    with pytest.raises(ValueError, match="order"):
        compare(rows)


def test_pedestrian():
    rows = read(DATA/"walking-turns.csv")
    assert len({tuple(r[k] for k in ("direction", "pace_index", "step", "start")) for r in rows}) == 54
    assert all(r["hit"] == "False" and r["cleared"] == "True" for r in rows)
