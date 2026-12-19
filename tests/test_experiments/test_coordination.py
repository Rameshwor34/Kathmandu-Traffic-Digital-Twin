from types import SimpleNamespace

import pytest

from traffic_twin.experiments.controllers import ControllerContext, make_controller
from traffic_twin.experiments.signals import SafetyMonitor, SignalTiming


def start(targets):
    programs = {s: [(10, "Gr"), (10, "rG")] for s in "ab"}
    context = ControllerContext(SignalTiming(3, 2, 6, 60), programs)
    control = make_controller("coordinated", {"default_cycle_s": 30, "targets": targets}, context)
    states = {}
    light = SimpleNamespace(getIDList=lambda: list(programs), setRedYellowGreenState=states.__setitem__)
    conn = SimpleNamespace(trafficlight=light)
    control.start(conn, list(programs))
    return conn, control, states


def test_offsets_align_distinct_stages_and_wrap_without_drift():
    conn, control, states = start({"a": [0, 0], "b": [1, 37]})
    monitor = SafetyMonitor(control.context.timing)
    starts = {"a": [], "b": []}
    previous = {}
    for t in range(151):
        for signal, target in (("a", "Gr"), ("b", "rG")):
            monitor.observe(signal, states[signal])
            if states[signal] == target and previous.get(signal) != target:
                starts[signal].append(t)
        previous = states.copy()
        control.step(conn, t + 1)
    assert starts == {"a": [0, 30, 60, 90, 120, 150], "b": [37, 67, 97, 127]}
    assert not monitor.violations
    assert not monitor.short_all_red


@pytest.mark.parametrize("targets", [
    {"a": [0, 0]}, {"a": [0, 0], "b": [2, 0]}, {"a": [0, 0], "b": [1, -1]},
])
def test_reject_bad_targets(targets):
    with pytest.raises(ValueError):
        start(targets)
