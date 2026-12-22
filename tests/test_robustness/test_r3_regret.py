"""The regret study on the lane-count copy must use the published R2 draws and the shared regret code."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def study(monkeypatch):
    pytest.importorskip("libsumo")
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), str(ROOT / "src"), *sys.path])
    import run_r3_regret
    return run_r3_regret


def test_every_tier_has_the_published_five_arm_runs(study):
    for tier in study.TIERS:
        rows = study.published(tier)
        assert len(rows) == 9 * 32 * 2 * 5
        assert len({(r["seed"], r["arm"]) for r in rows}) == len(rows)


def test_one_file_with_all_arms_gives_the_published_regret(study):
    """Feeding the R2 runs through the R3l path must reproduce R2 exactly."""
    cases, summary = study.missed.regret(lambda t: study.missed.cells_to_table(study.published(t), t))
    old, old_summary = study.missed.analyse((0,))
    assert [{"missed_pct": 0, **r} for r in cases] == old
    assert [{"missed_pct": 0, **r} for r in summary] == old_summary


def test_published_tables_rebuild(study):
    if not (study.OUT / "decision.json").is_file():
        pytest.skip("R3l is not published")
    cases, summary, _ = study.analyse()
    assert (study.OUT / "cases.csv").read_text(encoding="utf-8") == study.text(cases)
    assert (study.OUT / "summary.csv").read_text(encoding="utf-8") == study.text(summary)


def test_wider_ranges_start_at_the_old_edges(study):
    run = study.run_r3
    for family, axes in run.WIDER.items():
        for axis, values in axes.items():
            assert set(values) - set(run.GRIDS[family][axis])
