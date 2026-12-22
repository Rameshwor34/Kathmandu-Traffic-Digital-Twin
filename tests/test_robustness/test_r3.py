"""R3 comparison rule and partial detection on small fixtures."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("networkx")


@pytest.fixture
def scripts(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(Path(__file__).resolve().parents[2] / "scripts"), *sys.path])
    import analyse_r3
    import run_r3
    return SimpleNamespace(analyse=analyse_r3, run=run_r3)


def table(actuated, pressure, level=2500, arms=None):
    base = dict(fixed_time=90, coordinated=80, webster=50, actuated=actuated, max_pressure=pressure)
    return {("balanced", level, a): {s: v + s / 1000 for s in range(511, 521)}
            for a, v in base.items() if not arms or a in arms}


def test_flip_at_high_demand_changes_the_picture(scripts):
    cases, _ = scripts.analyse.compare(table(20, 30), table(35, 30), "x")
    assert (cases[0]["leader_changed"], cases[0]["gap_flipped"], cases[0]["gap_s"]) == (1, 1, 5)
    assert scripts.analyse.verdict(cases)
    # The same flip below 2,500 veh/h in one case is not enough.
    cases, _ = scripts.analyse.compare(table(20, 30, 1500), table(35, 30, 1500), "x")
    assert not scripts.analyse.verdict(cases)


def test_missing_arms_fall_back_to_the_baseline(scripts):
    cases, arms = scripts.analyse.compare(table(20, 30), table(0, 40, arms={"max_pressure"}), "detect10")
    assert cases[0]["gap_s"] == -20 and cases[0]["leader"] == "actuated"
    assert {a["arm"]: a["change_s"] for a in arms} == dict(
        fixed_time=0, coordinated=0, webster=0, actuated=0, max_pressure=10)


def test_missed_vehicles_are_fixed_and_match_the_rate(scripts):
    controller = scripts.run.PartialDetection({"miss": 0.2, "seed": 511}, SimpleNamespace())
    seen = [controller.missed(f"v{i:06d}") for i in range(5000)]
    assert seen == [controller.missed(f"v{i:06d}") for i in range(5000)]
    assert sum(seen) / 5000 == pytest.approx(0.2, abs=0.02)
