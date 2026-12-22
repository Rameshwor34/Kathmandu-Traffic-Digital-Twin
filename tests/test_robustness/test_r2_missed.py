"""The missed-vehicle regret study must reproduce R2 when nothing is missed."""
import csv
import sys
from pathlib import Path

import pytest

pytest.importorskip("networkx")
ROOT = Path(__file__).resolve().parents[2]


def test_zero_missed_reproduces_the_published_regret(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), *sys.path])
    import run_r2_missed as study
    cases, summary = study.analyse((0,))
    with (ROOT / "research/results/robustness/r2/arms.csv").open(encoding="utf-8", newline="") as stream:
        published = {(r["tier"], r["pattern"], int(r["level_veh_h"]), r["arm"]): float(r["regret_s"])
                     for r in csv.DictReader(stream) if r["choice_set"] == "primary"}
    assert len(cases) == 27 and len(summary) == 3
    for row in cases:
        for arm in study.ARMS:
            assert row[f"regret_{arm}_s"] == pytest.approx(
                published[row["tier"], row["pattern"], row["level_veh_h"], arm], abs=0.002)
