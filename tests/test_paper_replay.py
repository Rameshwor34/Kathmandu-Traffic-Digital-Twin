"""The Unity paper replay uses the documented extreme case and is always labelled."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("networkx")
ROOT = Path(__file__).resolve().parents[1]


def test_case_is_the_largest_published_gap(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), str(ROOT / "src"), *sys.path])
    import export_paper_replay as export
    rows = export.read(ROOT / "research/results/robustness/r2/runs_high.csv")
    (draw, seed), pool = export.choose(rows)
    assert pool == 64
    delay = {r["arm"]: float(r["mean_delay_s"]) for r in rows if int(r["seed"]) == seed
             and int(r["draw"]) == draw and r["pattern"] == export.PATTERN}
    assert delay["max_pressure"] - delay["actuated"] == pytest.approx(237.837, abs=0.01)


def test_unity_knows_both_recordings_and_shows_the_label():
    runtime = ROOT / "unity/KTDT/Assets/KtdtRuntime"
    replay = (runtime / "ValleyReplay.cs").read_text(encoding="utf-8-sig")
    explorer = (runtime / "ValleyExplorer.cs").read_text(encoding="utf-8-sig")
    for name in ("paper_actuated", "paper_max_pressure"):
        assert f'"{name}"' in replay and f'"{name}"' in explorer
    assert "replay.Description" in explorer
