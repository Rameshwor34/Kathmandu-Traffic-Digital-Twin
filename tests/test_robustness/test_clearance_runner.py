"""Unit tests of simulation accounting, controller occasions and the fixed input design."""
import gzip
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import audit_cologne as audit
import clearance_core as core
import clearance_logs as logs
import run_cologne as city


def test_uninserted_unknown_and_completed_accounting(tmp_path):
    path = tmp_path / "trip.xml.gz"
    with gzip.open(path, "wt") as f:
        f.write('<tripinfos><tripinfo id="a" arrival="999" timeLoss="3.21" departDelay="4"/>'
                '<tripinfo id="b" arrival="-1" timeLoss="600" departDelay="0"/>'
                '<tripinfo id="noncohort"/></tripinfos>')
    before = core.snapshot(path, {"a": 600, "b": 1000, "c": 2222.25}, 3600)
    assert before["a"] == ("finished", 999, 7.21)
    assert before["c"] == ("outside", -1, 1377.75)
    after = dict(before, b=("finished", 3800, 606), c=("outside", -1, 4977.75))
    assert core.residuals(before, after) == [["b", "unfinished", "finished", 6],
                                             ["c", "outside", "outside", 3600]]
    for wrong in (dict(after, b=("unfinished", -1, 599)), dict(after, a=("finished", 998, 7.21)),
                  dict(after, b=("finished", 2000, 606)), {"b": after["b"]}):
        with pytest.raises(ValueError):
            core.residuals(before, wrong)


def test_detector_and_stage_audit():
    states = {"s": [(30, "Gr"), (20, "gG")]}
    links = {("s", 0): ("A", "B"), ("s", 1): ("A", "C")}
    flow = {("s", ("A", "B")): 3, ("s", ("A", "C")): 2}
    missed = list(audit.visits(states, links, {("s", "Gr")}, flow))
    assert missed == [dict(signal="s", stage=1, scheduled=5, exclusive_unserved=2)]
    # An incoming lane is instrumented for the second phase only.
    sim = SimpleNamespace(inductionloop=SimpleNamespace(getIDList=lambda: ["D"],
                                                       getLaneID=lambda d: "in_1"),
                          trafficlight=SimpleNamespace(getControlledLinks=lambda s:
                                                      [[("in_0",)], [("in_1",)]]))
    ctx = SimpleNamespace(programs=states)
    assert core.diagnostics(sim, ctx, ["s"], None, True, True)[1:] == (1, 1)


def test_adaptive_uses_observed_count_and_resets_on_min_green():
    ctrl = city.Adaptive({}, SimpleNamespace(timing=SimpleNamespace(min_green_s=6)))
    ctrl.due = {}
    ctrl.parameters = {"intervals": (10, 30)}
    ctrl._queues = {"s": Counter(A=12)}
    ctrl.pressures = lambda s, queues: [0, 0]
    driver = SimpleNamespace(signal="s", green_s=6, stage=0)
    ctrl.decide(None, driver)
    assert ctrl.due["s"] == 36
    ctrl._queues["s"]["A"] = 11
    driver.green_s = 16
    ctrl.decide(None, driver)
    assert ctrl.due["s"] == 36
    driver.green_s = 36
    ctrl.decide(None, driver)
    assert ctrl.due["s"] == 46
    driver.green_s = 6
    ctrl.decide(None, driver)
    assert ctrl.due["s"] == 16


def test_native_and_copied_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(city, "CACHE", tmp_path)
    trips = [("A", 12, "r s", 1, "pkw"), ("B", 13.5, "a b", -1, "pkw")]
    path, n = city.routes([], trips, 94104, 1.0, 0.0)
    assert n == 2 and [r[1] for r in core.read_routes(path)] == [12, 13.5]
    path, n = city.routes([], trips, 94104, 2.0, 0.0)
    assert n == 4 and len({r[0] for r in core.read_routes(path)}) == 4
    rounds = list(city.draws(False))
    assert [r[3] for r in rounds] == list(range(95101, 95197))
    assert all(a[4:] == b[4:] for a, b in zip(rounds[::2], rounds[1::2]))


def test_log_events_and_individuals_differ():
    events = logs.events(["Teleporting vehicle 'v'; waited too long (yield)",
                          "Teleporting vehicle 'v'; waited too long (wrong lane)",
                          "Teleporting vehicle 'q'; waited too long (jam)",
                          "Vehicle 'q' performs emergency braking"], {"v"}, {"v"})
    assert events == dict(jam=1, yield_events=1, wrong_lane=1, cohort_starts=2,
                          cohort_vehicles=1, pending_vehicles=1, braking=1, other=0)
