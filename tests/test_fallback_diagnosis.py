"""Offline checks for the 2x2 fallback diagnosis and its link to the replication tables."""
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def report(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import report_recovery
    return report_recovery


def test_tables_rebuild_in_any_file_order(report):
    runs, events = report.read("runs.csv"), report.read("events.csv")
    assert len(runs) == 72
    for name, rows in zip(("summary", "effects", "lanes"), report.summarize(runs[::-1], events[::-1])):
        assert report.base.csv_text(rows) == (report.OUT / f"{name}.csv").read_text(encoding="utf-8")


def test_design_is_a_complete_factorial(report):
    assert sorted(report.DESIGN.values()) == [(False, 60), (False, 150), (True, 60), (True, 150)]
    for name, weights in report.EFFECTS.items():
        assert sum(weights.values()) == 0
        changed = {tuple(np.subtract(report.DESIGN[a], report.DESIGN[b]) != 0)
                   for a, wa in weights.items() for b, wb in weights.items() if wa > 0 > wb}
        if name != "interaction":
            assert changed in ({(True, False)}, {(False, True)})  # exactly one setting


def test_fallback_and_bounded_reproduce_the_published_contrast(report):
    data = report.cube(report.read("runs.csv"))["measured_starts"]
    published = next(c for c in report.base.read("contrasts.csv")
                     if c["group"] == "all" and c["metric"] == "teleports")
    assert (data["fallback"] - data["bounded"]).mean() == pytest.approx(
        float(published["fallback_minus_bounded"]), abs=1e-6)
    effects = {e["effect"]: float(e["mean"]) for e in report.read("effects.csv")
               if e["metric"] == "measured_starts"}
    path_a = effects["fixed margin, limit 60"] + effects["raise limit, fixed margin"]
    path_b = effects["raise limit, learned margin"] + effects["fixed margin, limit 150"]
    assert path_a == pytest.approx(path_b, abs=3e-6)
    assert path_a == pytest.approx(float(published["fallback_minus_bounded"]), abs=3e-6)


def test_missing_mispaired_or_unreconciled_runs_are_rejected(report):
    runs, events = report.read("runs.csv"), report.read("events.csv")
    with pytest.raises(ValueError, match="one run"):
        report.validate_new(runs[1:], events)
    with pytest.raises(ValueError, match="unpaired"):
        report.validate_new([{**runs[0], "routes_sha256": "0" * 64}, *runs[1:]], events)
    with pytest.raises(ValueError, match="unreconciled"):
        report.validate_new(runs, events[1:])
    with pytest.raises(ValueError, match="arm"):
        report.validate_new(runs + [{**runs[0], "policy": "other"}], events)


def test_priority_limit_matches_the_mode_table(report):
    pytest.importorskip("networkx")
    movement = pytest.importorskip("movement_dqn")
    if not (Path(movement.ROOT) / "data/derived/s6_subnet/corridor.net.xml").exists():
        pytest.skip("corridor subnetwork not available")
    from types import SimpleNamespace
    from study_recovery import make_arm
    ctx = SimpleNamespace()
    for mode, limit in movement.PRIORITY_LIMITS.items():
        assert movement.Movement(ctx, 14, mode, 0, 3000).priority_limit == limit
    assert movement.Movement(ctx, 14, "train", 0, 3000).priority_limit is None
    kept, removed = make_arm(ctx, "bounded150"), make_arm(ctx, "deadline")
    assert (kept.mode, kept.priority_limit) == ("bounded", 150)
    assert (removed.mode, removed.priority_limit) == ("deadline", 60)
