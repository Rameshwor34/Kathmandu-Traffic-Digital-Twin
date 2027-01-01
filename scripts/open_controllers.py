"""Controller variants for the open-question study. See research/results/robustness/open/plan.md."""
import hashlib
from types import SimpleNamespace

from run_r3 import PartialActuated
from traffic_twin.experiments.controllers import (ACTUATED_TYPE, ActuatedController,
                                                  MaxPressureController, controlled_links)
from traffic_twin.experiments.signals import StageDriver, clearance_states, stages_from_program
from traffic_twin.experiments.webster import plan, stage_flow_ratios

OUTAGE_S = 300


def fraction(*parts):
    """A fixed number in [0, 1) for these labels."""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64


def dark(edge, now, rate, seed):
    """Whether the camera on this approach road is down in this five-minute block."""
    return fraction("outage", seed, edge, int(now) // OUTAGE_S) < rate


class HiddenPressure(MaxPressureController):
    """Max-pressure that never sees the listed vehicles, or sees nothing on a dark road."""

    def step(self, conn, time_s):
        self.now = time_s
        super().step(conn, time_s)

    def queues(self, conn):
        p = self.parameters

        def visible(edge):
            if "outage" in p and dark(edge, self.now, p["outage"], p["seed"]):
                return []
            return [v for v in conn.edge.getLastStepVehicleIDs(edge) if v not in p.get("hidden", ())]
        return super().queues(SimpleNamespace(edge=SimpleNamespace(getLastStepVehicleIDs=visible),
                                              vehicle=conn.vehicle))


class OutageActuated(PartialActuated):
    """SUMO's actuated logic while whole approach roads go dark. A vehicle on a dark road carries
    the twin type that the detectors ignore, and gets its own type back on any other road."""

    def start(self, conn, signals):
        super().start(conn, signals)
        self.edges = sorted({e for s in signals for e in self.context.approaches[s]})

    def step(self, conn, time_s):
        for edge in self.edges:
            off = dark(edge, time_s, self.parameters["outage"], self.parameters["seed"])
            for v in conn.edge.getLastStepVehicleIDs(edge):
                kind = conn.vehicle.getTypeID(v)
                if off != kind.endswith("_unseen"):
                    conn.vehicle.setType(v, kind + "_unseen" if off else kind.removesuffix("_unseen"))


class ForecastActuated(ActuatedController):
    """The longest green of every stage is a factor times the Webster green for a forecast."""

    def start(self, conn, signals):
        light, timing, p = conn.trafficlight, self.context.timing, self.parameters
        extra = {"vTypes": p["seen"]} if "seen" in p else {}
        for signal in signals:
            stages = [s for s, _ in stages_from_program(self.context.programs[signal])]
            ratios = stage_flow_ratios(controlled_links(conn, signal), stages,
                                       self.context.expected_flow[signal],
                                       saturation_flow=p["saturation_flow"], permitted_factor=0.5)
            greens = plan(ratios, clearance_s=timing.clearance_s, min_green_s=timing.min_green_s,
                          max_cycle_s=p["max_cycle_s"]).greens_s
            phases = []
            for i, stage in enumerate(stages):
                longest = min(180, max(timing.min_green_s, round(p["factor"] * greens[i])))
                yellow, red = clearance_states(stage, stages[(i + 1) % len(stages)])
                phases += [light.Phase(timing.min_green_s, stage, timing.min_green_s, longest),
                           light.Phase(timing.yellow_s, yellow, timing.yellow_s, timing.yellow_s),
                           light.Phase(timing.all_red_s, red, timing.all_red_s, timing.all_red_s)]
            light.setProgramLogic(signal, light.Logic(
                "ktdt_forecast", ACTUATED_TYPE, 0, phases,
                {"max-gap": str(p["max_gap_s"]), "detector-gap": str(p["detector_gap_s"]), **extra}))
            light.setProgram(signal, "ktdt_forecast")


class SecondPressure:
    """Max-pressure written again from Varaiya (2013), sharing no calculation with the first one.

    Each vehicle's position is followed along its own route list, where the first version asks SUMO
    for the next signal. Stages, clearance and minimum green come from the shared stage driver.
    """

    def __init__(self, parameters, context):
        self.p, self.c = parameters, context

    def start(self, conn, signals):
        self.signals = list(signals)
        self.drivers, self.serves, self.entry = {}, {}, {}
        for s in signals:
            stages = [x for x, _ in stages_from_program(self.c.programs[s])]
            self.drivers[s] = StageDriver(s, stages, self.c.timing)
            self.drivers[s].start(conn)
            table = []
            for state in stages:
                lanes = {}
                for light, options in zip(state, conn.trafficlight.getControlledLinks(s)):
                    for lane, exit_lane, _ in options:
                        move = lane.rpartition("_")[0], exit_lane.rpartition("_")[0]
                        self.entry[move] = s
                        rate = 1.0 if light == "G" else self.p["permitted_factor"] if light == "g" else 0.0
                        old = lanes.setdefault(move, {}).get(lane, 0.0)
                        lanes[move][lane] = max(old, rate)
                table.append({m: sum(v.values()) for m, v in lanes.items() if any(v.values())})
            self.serves[s] = table
        self.roads = sorted({e for s in signals for e in self.c.approaches[s]})
        self.owner = {e: s for s in signals for e in self.c.approaches[s]}

    def waiting(self, conn):
        """Vehicles per movement, for those whose next signal is within reach."""
        count = {}
        for road in self.roads:
            for v in conn.edge.getLastStepVehicleIDs(road):
                route, i = conn.vehicle.getRoute(v), conn.vehicle.getRouteIndex(v)
                left = -conn.vehicle.getLanePosition(v)
                for a, b in zip(route[i:], route[i + 1:]):
                    left += self.p["lengths"][a]
                    if (a, b) in self.entry:
                        if self.entry[a, b] == self.owner[road] and left <= self.p["reach_m"]:
                            count[a, b] = count.get((a, b), 0) + 1
                        break
                    if left > self.p["reach_m"]:
                        break
        return count

    def worth(self, signal, count):
        values = []
        for moves in self.serves[signal]:
            total = 0.0
            for (a, b), rate in moves.items():
                ahead = self.c.downstream.get((signal, b))
                full = 0.0
                if ahead:
                    onward = [n for (x, _), n in count.items() if x == ahead[1]]
                    if onward:
                        full = sum(n * (n / sum(onward)) for n in onward)
                total += rate * (count.get((a, b), 0) - full)
            values.append(total)
        return values

    def step(self, conn, time_s):
        count = None
        for s in self.signals:
            self.drivers[s].tick(conn)
        for s in self.signals:
            d = self.drivers[s]
            if d.ready and (d.green_s - self.c.timing.min_green_s) % self.p["decision_interval_s"] == 0:
                if count is None:
                    count = self.waiting(conn)
                worth = self.worth(s, count)
                top = max(range(len(worth)), key=lambda i: (worth[i], -i))
                if worth[top] > worth[d.stage]:
                    d.request(top)
            d.show(conn)


class Officer:
    """Any controller, with one signal held to a fixed 25 s rotation between two times."""

    def __init__(self, control, signal, edges, begin, end):
        self.control, self.signal, self.edges = control, signal, edges
        self.begin, self.end, self.queue, self.now = begin, end, [], 0

    def start(self, conn, signals):
        self.control.start(conn, signals)
        self.native = not hasattr(self.control, "drivers")
        if not self.native:
            decide = self.control.decide

            def choose(conn, driver):
                if driver.signal == self.signal and self.begin <= self.now < self.end:
                    if driver.green_s >= 25:
                        driver.request((driver.stage + 1) % len(driver.stages))
                else:
                    decide(conn, driver)
            self.control.decide = choose

    def step(self, conn, time_s):
        self.now = int(time_s)
        self.queue.append(sum(conn.edge.getLastStepHaltingNumber(e) for e in self.edges))
        light = conn.trafficlight
        if self.native and self.begin < self.end and self.now in (self.begin, self.end):
            phase, left = light.getPhase(self.signal), max(1, light.getNextSwitch(self.signal) - time_s)
            if self.now == self.begin:
                old = next(x for x in light.getAllProgramLogics(self.signal) if x.programID == "ktdt_actuated")
                light.setProgramLogic(self.signal, light.Logic("officer", 0, phase, [
                    light.Phase(25 if i % 3 == 0 else p.duration, p.state)
                    for i, p in enumerate(old.phases)], {}))
                light.setProgram(self.signal, "officer")
            else:
                light.setProgram(self.signal, "ktdt_actuated")
            light.setPhase(self.signal, phase)
            light.setPhaseDuration(self.signal, left)
        self.control.step(conn, time_s)


__all__ = ["ForecastActuated", "HiddenPressure", "Officer", "OutageActuated", "SecondPressure",
           "dark", "fraction"]
