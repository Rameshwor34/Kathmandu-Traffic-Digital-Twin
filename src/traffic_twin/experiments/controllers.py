"""Signal controllers for the corridor experiments (S6 interface, S7 baselines).

* ``net_program``: netconvert's placeholder program, unchanged. Not a baseline.
* ``fixed_time``: one plan per signal, the same for every demand.
* ``webster``: fixed plan computed from the EXPECTED flows of the demand being run,
  not from the seed's own arrivals.
* ``actuated``: SUMO's built-in gap-based actuation.
* ``max_pressure``: Varaiya (2013), acyclic, with perfect detection of vehicles
  and their next turn within ``reach_m`` of the signal.

* ``coordinated``: common cycle with offsets for nominated through stages.

All except the placeholder share stages, yellow, all-red and minimum green
(:mod:`traffic_twin.experiments.signals`).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Protocol, Sequence

from traffic_twin.experiments.signals import (
    SignalError,
    SignalTiming,
    StageDriver,
    clearance_states,
    stages_from_program,
)
from traffic_twin.experiments.webster import Link, WebsterPlan, plan, stage_flow_ratios


ACTUATED_TYPE = 3  # traci.constants.TRAFFICLIGHT_TYPE_ACTUATED


@dataclass(frozen=True)
class ControllerContext:
    """What a controller may know about the network and the expected demand."""

    timing: SignalTiming
    programs: Mapping[str, Sequence[tuple[float, str]]]
    approaches: Mapping[str, Sequence[str]] = field(default_factory=dict)
    # (signal, departing edge) -> (next signal, its approach edge)
    downstream: Mapping[tuple[str, str], tuple[str, str]] = field(default_factory=dict)
    # signal -> {(approach edge, departing edge): expected vehicles/hour}
    expected_flow: Mapping[str, Mapping[tuple[str, str], float]] = field(default_factory=dict)


class Controller(Protocol):
    """Drives the corridor's signals through a TraCI connection."""

    def start(self, conn: Any, signals: Sequence[str]) -> None:
        """Called once, before the first simulation step."""

    def step(self, conn: Any, time_s: float) -> None:
        """Called after every simulation step."""


def _require_signals(conn: Any, signals: Sequence[str]) -> None:
    missing = set(signals) - set(conn.trafficlight.getIDList())
    if missing:
        raise ValueError(f"signals not in the simulation: {sorted(missing)}")


def controlled_links(conn: Any, signal: str) -> list[Link]:
    """Links by state index, as the running simulation defines them."""
    links = []
    for index, options in enumerate(conn.trafficlight.getControlledLinks(signal)):
        if len({(a, b) for a, b, _ in options}) != 1:
            raise SignalError(f"{signal}: link {index} controls {len(options)} connections")
        incoming, outgoing, _ = options[0]
        from_edge, lane = incoming.rsplit("_", 1)
        links.append(Link(from_edge, int(lane), outgoing.rsplit("_", 1)[0]))
    return links


class NetProgramController:
    """Keep the static programs written in the network file (placeholders)."""

    def start(self, conn: Any, signals: Sequence[str]) -> None:
        _require_signals(conn, signals)

    def step(self, conn: Any, time_s: float) -> None:
        return None


class _StageController:
    """Common part of the controllers that drive stages themselves."""

    def __init__(self, parameters: Mapping[str, Any], context: ControllerContext | None) -> None:
        if context is None:
            raise ValueError("this controller needs a ControllerContext")
        self.parameters, self.context = parameters, context
        self.drivers: dict[str, StageDriver] = {}

    def start(self, conn: Any, signals: Sequence[str]) -> None:
        _require_signals(conn, signals)
        for signal in signals:
            stages = [s for s, _ in stages_from_program(self.context.programs[signal])]
            self.drivers[signal] = StageDriver(signal, stages, self.context.timing)
        self.prepare(conn)
        for driver in self.drivers.values():
            driver.start(conn)

    def step(self, conn: Any, time_s: float) -> None:
        for driver in self.drivers.values():
            driver.tick(conn)
        for driver in self.drivers.values():
            if driver.ready:
                self.decide(conn, driver)
            driver.show(conn)

    def prepare(self, conn: Any) -> None:
        raise NotImplementedError

    def decide(self, conn: Any, driver: StageDriver) -> None:
        raise NotImplementedError


class _PlanController(_StageController):
    """Serves the stages in order, each for a fixed green time."""

    greens: dict[str, tuple[int, ...]]

    def decide(self, conn: Any, driver: StageDriver) -> None:
        if driver.green_s >= self.greens[driver.signal][driver.stage]:
            driver.request((driver.stage + 1) % len(driver.stages))


class FixedTimeController(_PlanController):
    """Given cycle lengths, with splits in proportion to the placeholder greens."""

    def prepare(self, conn: Any) -> None:
        cycles, self.greens = self.parameters.get("cycle_s", {}), {}
        unknown = set(cycles) - set(self.drivers)
        if unknown:
            raise ValueError(f"cycle_s names unknown signals: {sorted(unknown)}")
        timing = self.context.timing
        for signal in self.drivers:
            durations = [d for _, d in stages_from_program(self.context.programs[signal])]
            cycle = int(cycles.get(signal, self.parameters["default_cycle_s"]))
            split = plan(
                [d / sum(durations) for d in durations], clearance_s=timing.clearance_s,
                min_green_s=timing.min_green_s, max_cycle_s=cycle,
            )  # the ratios sum to 1, which selects exactly max_cycle_s
            self.greens[signal] = split.greens_s


class CoordinatedController(FixedTimeController):
    """Align each reference green to its requested time modulo a common cycle.

    Extend only the initial stage during warm-up. This avoids starting midway
    through a clearance or truncating a green at simulation time zero.
    """

    def prepare(self, conn: Any) -> None:
        if self.parameters.get("cycle_s"):
            raise ValueError("coordination requires one common cycle")
        super().prepare(conn)
        cycle = int(self.parameters["default_cycle_s"])
        targets = self.parameters["targets"]
        if set(targets) != set(self.drivers):
            raise ValueError("need one coordination target per signal")
        self.startup = {}
        clearance = self.context.timing.clearance_s
        for signal, greens in self.greens.items():
            stage, offset = targets[signal]
            if type(stage) is not int or not 0 <= stage < len(greens):
                raise ValueError(f"invalid reference stage for {signal}")
            if type(offset) is not int or offset < 0:
                raise ValueError(f"invalid offset for {signal}")
            if sum(greens) + len(greens) * clearance != cycle:
                raise ValueError("inconsistent cycle length")
            self.startup[signal] = (offset - sum(greens[:stage]) - stage * clearance) % cycle

    def decide(self, conn: Any, driver: StageDriver) -> None:
        duration = self.greens[driver.signal][driver.stage] + self.startup.get(driver.signal, 0)
        if driver.green_s >= duration:
            self.startup.pop(driver.signal, None)
            super().decide(conn, driver)


class WebsterController(_PlanController):
    def prepare(self, conn: Any) -> None:
        self.greens, self.plans = {}, {}
        timing = self.context.timing
        for signal, driver in self.drivers.items():
            ratios = stage_flow_ratios(
                controlled_links(conn, signal), driver.stages,
                self.context.expected_flow[signal],
                saturation_flow=float(self.parameters["saturation_flow_veh_h_lane"]),
                permitted_factor=float(self.parameters["permitted_factor"]),
            )
            result: WebsterPlan = plan(
                ratios, clearance_s=timing.clearance_s, min_green_s=timing.min_green_s,
                max_cycle_s=int(self.parameters["max_cycle_s"]),
            )
            self.plans[signal], self.greens[signal] = result, result.greens_s

    def describe(self) -> dict[str, Any]:
        return {
            s: {"cycle_s": p.cycle_s, "greens_s": list(p.greens_s),
                "flow_ratio_sum": round(sum(p.flow_ratios), 4), "oversaturated": p.oversaturated}
            for s, p in self.plans.items()
        }


class ActuatedController:
    """SUMO's own actuated logic on the shared stages and clearance times."""

    def __init__(self, parameters: Mapping[str, Any], context: ControllerContext | None) -> None:
        if context is None:
            raise ValueError("this controller needs a ControllerContext")
        self.parameters, self.context = parameters, context

    def start(self, conn: Any, signals: Sequence[str]) -> None:
        _require_signals(conn, signals)
        light, timing = conn.trafficlight, self.context.timing
        for signal in signals:
            stages = [s for s, _ in stages_from_program(self.context.programs[signal])]
            phases = []
            for i, stage in enumerate(stages):
                yellow, red = clearance_states(stage, stages[(i + 1) % len(stages)])
                phases.append(
                    light.Phase(timing.min_green_s, stage, timing.min_green_s, timing.max_green_s)
                )
                phases.append(light.Phase(timing.yellow_s, yellow, timing.yellow_s, timing.yellow_s))
                if timing.all_red_s:
                    phases.append(light.Phase(timing.all_red_s, red, timing.all_red_s, timing.all_red_s))
            logic = light.Logic(
                "ktdt_actuated", ACTUATED_TYPE, 0, phases,
                {"max-gap": str(self.parameters["max_gap_s"]),
                 "detector-gap": str(self.parameters["detector_gap_s"])},
            )
            light.setProgramLogic(signal, logic)
            light.setProgram(signal, "ktdt_actuated")

    def step(self, conn: Any, time_s: float) -> None:
        return None


class MaxPressureController(_StageController):
    """Serve the stage with the largest pressure, re-deciding every few seconds.

    Pressure of a movement = vehicles waiting to make it, minus the vehicles on the
    road it leads to (each next turn weighted by its observed share there). Roads
    leaving the corridor count as empty, as in Varaiya's model. A stage's pressure
    adds its movements, weighted by lanes and by ``permitted_factor`` if yielding.
    """

    def prepare(self, conn: Any) -> None:
        self.interval = int(self.parameters["decision_interval_s"])
        self.reach = float(self.parameters["reach_m"])
        if self.interval < 1 or self.reach <= 0:
            raise ValueError("decision_interval_s and reach_m must be positive")
        permitted = float(self.parameters["permitted_factor"])
        self.links = {s: controlled_links(conn, s) for s in self.drivers}
        self.weights: dict[str, list[dict[tuple[str, str], float]]] = {}
        for signal, driver in self.drivers.items():
            rows = []
            for state in driver.stages:
                lanes: dict[tuple[str, str, int], float] = {}
                for link, char in zip(self.links[signal], state):
                    key = (link.from_edge, link.to_edge, link.from_lane)
                    value = {"G": 1.0, "g": permitted}.get(char, 0.0)
                    lanes[key] = max(lanes.get(key, 0.0), value)
                row: dict[tuple[str, str], float] = {}
                for (a, b, _), value in lanes.items():
                    row[(a, b)] = row.get((a, b), 0.0) + value
                rows.append(row)
            self.weights[signal] = rows

    def queues(self, conn: Any) -> dict[str, Counter]:
        """Vehicles within reach of each signal, by the movement they will make."""
        found: dict[str, Counter] = {s: Counter() for s in self.drivers}
        for signal in self.drivers:
            for edge in self.context.approaches[signal]:
                for vehicle in conn.edge.getLastStepVehicleIDs(edge):
                    upcoming = conn.vehicle.getNextTLS(vehicle)
                    if not upcoming or upcoming[0][0] != signal or upcoming[0][2] > self.reach:
                        continue
                    link = self.links[signal][upcoming[0][1]]
                    found[signal][(link.from_edge, link.to_edge)] += 1
        return found

    def pressures(self, signal: str, queues: Mapping[str, Counter]) -> list[float]:
        def beyond(departing: str) -> float:
            target = self.context.downstream.get((signal, departing))
            if target is None:
                return 0.0
            turns = [n for (a, _), n in queues[target[0]].items() if a == target[1]]
            return sum(n * n for n in turns) / sum(turns) if turns else 0.0

        return [
            sum(w * (queues[signal][m] - beyond(m[1])) for m, w in row.items())
            for row in self.weights[signal]
        ]

    def step(self, conn: Any, time_s: float) -> None:
        self._queues: dict[str, Counter] | None = None  # read at most once per second
        super().step(conn, time_s)

    def decide(self, conn: Any, driver: StageDriver) -> None:
        if (driver.green_s - self.context.timing.min_green_s) % self.interval:
            return
        if self._queues is None:
            self._queues = self.queues(conn)
        values = self.pressures(driver.signal, self._queues)
        best = max(values)
        if best > values[driver.stage]:
            driver.request(values.index(best))


Factory = Callable[[Mapping[str, Any], "ControllerContext | None"], Controller]
CONTROLLERS: dict[str, Factory] = {
    "net_program": lambda parameters, context: NetProgramController(),
    "fixed_time": FixedTimeController,
    "coordinated": CoordinatedController,
    "webster": WebsterController,
    "actuated": ActuatedController,
    "max_pressure": MaxPressureController,
}


def make_controller(
    kind: str,
    parameters: Mapping[str, Any] | None = None,
    context: ControllerContext | None = None,
) -> Controller:
    try:
        factory = CONTROLLERS[kind]
    except KeyError:
        raise ValueError(f"unknown controller {kind!r}; known: {sorted(CONTROLLERS)}") from None
    return factory(dict(parameters or {}), context)


__all__ = [
    "ActuatedController",
    "CONTROLLERS",
    "Controller",
    "ControllerContext",
    "CoordinatedController",
    "FixedTimeController",
    "MaxPressureController",
    "NetProgramController",
    "WebsterController",
    "controlled_links",
    "make_controller",
]
