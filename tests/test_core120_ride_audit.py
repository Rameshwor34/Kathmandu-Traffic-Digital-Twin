"""Verify published timing and crossing data, including negative controls."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_ride_audit import junctions, read, summarize

ROOT = Path(__file__).resolve().parents[1]/"research/results/explorer/precision"


def test_trials():
    rows = read(ROOT/"crowds.csv")
    junctions(rows)
    coordinated = [row for row in rows if row["coordinated"] == "True"]
    assert len(coordinated) == 162
    assert all(row["overlap"] == "False" and row["uncleared"] == "0" for row in coordinated)
    assert sum(int(row["uncleared"]) > 0 for row in rows) == 72
    with pytest.raises(ValueError, match="Incomplete"):
        junctions(rows[1:])
    coordinated[0]["last_clear_s"] = "19"
    with pytest.raises(ValueError, match="Enumeration"):
        junctions(rows)


def test_timing():
    rows = read(ROOT/"profile-roadside.csv")
    result = summarize(rows, 5400)
    assert result["over50"] == 2 and result["worst"] == 74.77
    with pytest.raises(ValueError, match="Missing"):
        summarize(rows[::-1], 5400)
    rows[10]["ms"] = "nan"
    with pytest.raises(ValueError, match="Invalid"):
        summarize(rows, 5400)
