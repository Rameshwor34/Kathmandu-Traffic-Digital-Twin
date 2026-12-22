"""The capacity check must follow from the published measurements and the subnet widths."""
import csv
import sys
from pathlib import Path

import pytest

pytest.importorskip("networkx")
ROOT = Path(__file__).resolve().parents[2]


def test_measured_law_and_exported_table(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), *sys.path])
    import check_capacity as check
    if not check.batch.NET.is_file():
        pytest.skip("the corridor subnet is not built")
    rate, low, high, lane, rows = check.table()
    assert rate == pytest.approx(523.6, abs=0.1) and low < rate < high
    with (ROOT / "research/evidence/capacity_check.csv").open(encoding="utf-8", newline="") as stream:
        assert [{k: str(v) for k, v in r.items()} for r in rows] == list(csv.DictReader(stream))
    ratios = [r["model_over_law"] for r in rows]
    assert (min(ratios), max(ratios)) == (0.49, 1.53) and sum(v > 1.5 for v in ratios) == 5
