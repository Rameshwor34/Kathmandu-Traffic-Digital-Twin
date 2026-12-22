"""Replay the two measured fallback teleports with read-only, one-second lane observations."""
import csv
from tempfile import TemporaryDirectory

from compare_movement import save, warnings
from movement_dqn import REPORT
from movement_fallback import make_controller
from movement_runs import WORK, SWEEP, inputs, route, run, sha


def archived(name):
    with (REPORT / name).open(encoding="utf-8", newline="") as stream:
        return [r for r in csv.DictReader(stream) if r["policy"] == "fallback"]


class Probe:
    def __init__(self, event):
        self.controller = make_controller(inputs(SWEEP)[-1], 3000)
        self.event = event
        self.end = int(float(event["time_s"]))
        self.rows = []

    def start(self, sim, signals):
        self.controller.start(sim, signals)

    def step(self, sim, now):
        if self.end - 300 < now <= self.end:
            self.observe(sim, now)
        self.controller.step(sim, now)

    def observe(self, sim, now):
        vehicle = self.event["vehicle"]
        lane = self.event["lane"]
        if sim.vehicle.getLaneID(vehicle) != lane:
            raise ValueError(f"{vehicle} off expected lane at {now}")
        durbar = lane == "169442477_2"
        receiving = "165226102#1_0" if durbar else "171215516#1_1"
        index = sim.vehicle.getRouteIndex(vehicle)
        if sim.vehicle.getRoute(vehicle)[index+1] != receiving.rsplit("_", 1)[0]:
            raise ValueError("receiving edge differs from scheduled route")
        state = ""
        if durbar:
            signal, link, _, _ = sim.vehicle.getNextTLS(vehicle)[0]
            if (signal, link) != ("durbar_marg", 24):
                raise ValueError("unexpected Durbar Marg link")
            state = sim.trafficlight.getRedYellowGreenState(signal)[link]
        ids = sim.lane.getLastStepVehicleIDs(receiving)
        self.rows.append(dict(
            demand=self.event["demand"], vehicle=vehicle, time_s=now, lane=lane,
            waiting_s=sim.vehicle.getWaitingTime(vehicle),
            speed_m_s=round(sim.vehicle.getSpeed(vehicle), 3),
            distance_to_end_m=round(sim.lane.getLength(lane)-sim.vehicle.getLanePosition(vehicle), 3),
            link_24=state, receiving_lane=receiving, receiving_vehicles=len(ids),
            receiving_halted=sim.lane.getLastStepHaltingNumber(receiving),
            short_through_halted="" if durbar else sim.lane.getLastStepHaltingNumber("1053862210_0"),
            short_uturn_halted="" if durbar else sim.lane.getLastStepHaltingNumber("1053862210_1"),
        ))


def replay(event, reference, label):
    demand = event["demand"]
    if sha(route(demand)) != reference["routes_sha256"]:
        raise ValueError(f"route mismatch: {demand}")
    probe = Probe(event)
    metrics = run(demand, label, probe)
    for key, expected in reference.items():
        if key == "policy":
            continue
        actual = metrics[key] if key in metrics else probe.controller.counts[key]
        if str(actual) != expected:
            raise ValueError(f"{demand} {key}: {actual} != {expected}")
    starts = warnings([metrics], label)
    expected = [r for r in archived("overload_events.csv") if r["demand"] == demand]
    if [dict(policy="fallback", **{k: str(v) for k, v in r.items()}) for r in starts] != expected:
        raise ValueError(f"teleport records changed: {demand}")
    return probe.rows


def main():
    runs = {r["demand"]: r for r in archived("overload_runs.csv")}
    events = [r for r in archived("overload_events.csv") if r["measured"] == "1"]
    if {r["lane"] for r in events} != {"169442477_2", "171215516#0_1"} or len(events) != 2:
        raise ValueError("expected two measured fallback sites")
    rows = []
    WORK.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=WORK) as label:
        for event in events:
            rows.extend(replay(event, runs[event["demand"]], label))
    if len(rows) != 600:
        raise ValueError("incomplete trace")
    save("fallback_trace.csv", rows)


if __name__ == "__main__":
    main()
