"""Execute and measure one corridor run (S6).

Timeline: ``warmup_s`` fills the network, ``measure_s`` is the evaluation window,
and ``drain_s`` lets measured vehicles finish while demand continues, so that the
end of the window is not artificially easy.

Metric definitions
* cohort: vehicles SCHEDULED to depart inside the window. Using the schedule and
  not the actual departure keeps vehicles that a jam held outside the network.
* delay: ``timeLoss + departDelay``. A cohort vehicle still driving at the end
  contributes its delay so far, and one that never entered contributes its whole
  wait. Both are lower bounds; ``unfinished`` and ``never_inserted`` count them.
* queue: vehicles slower than 0.1 m/s within ``queue_reach_m`` upstream of a
  signal, averaged over window seconds.
* throughput: vehicles that left the network during the window, per hour.
* load growth: mean number of vehicles driving or waiting to enter in the second
  half after the warm-up, over the first half. Above about 1.25 the demand exceeds
  capacity under this controller and delay depends on the run length.
* signal checks: :class:`~traffic_twin.experiments.signals.SafetyMonitor` on the
  lights SUMO showed over the whole run.
* teleports: teleport starts during the window; a run with many is unreliable.
"""

from __future__ import annotations

import math
import subprocess
import time
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import Any, Mapping, Sequence

from traffic_twin.experiments.controllers import Controller
from traffic_twin.experiments.demand import read_routes
from traffic_twin.experiments.signals import SafetyMonitor, SignalTiming
from traffic_twin.sumo.net_audit import SumoNet
from traffic_twin.sumo.netconvert import _tool_environment
from traffic_twin.sumo.smoke import find_sumo_executable
from traffic_twin.sumo.traci_runner import _free_port, load_traci


class ExperimentError(RuntimeError):
    """Raised when a run fails or its output cannot be trusted."""


@dataclass(frozen=True)
class Timeline:
    warmup_s: int
    measure_s: int
    drain_s: int

    def __post_init__(self) -> None:
        if self.warmup_s < 0 or self.measure_s <= 0 or self.drain_s < 0:
            raise ExperimentError("timeline needs warmup >= 0, measure > 0 and drain >= 0")

    @property
    def window(self) -> tuple[int, int]:
        return self.warmup_s, self.warmup_s + self.measure_s

    @property
    def end(self) -> int:
        return self.warmup_s + self.measure_s + self.drain_s


def approach_edges(
    net: SumoNet, signals: Sequence[str], reach_m: float, *, vclass: str = "passenger"
) -> dict[str, list[str]]:
    """Edges within ``reach_m`` upstream of each signal, not crossing another one.

    An edge is assigned to the nearest signal only, so no vehicle is counted in
    two queues.
    """
    incoming: dict[str, list[str]] = {}
    for edge in net.edges.values():
        if edge.allows(vclass):
            incoming.setdefault(edge.to_node, []).append(edge.id)
    best: dict[str, tuple[float, str]] = {}
    for signal in signals:
        queue = [(0.0, signal)]
        seen: dict[str, float] = {signal: 0.0}
        while queue:
            queue.sort()
            distance, node = queue.pop(0)
            for edge_id in incoming.get(node, ()):
                edge = net.edges[edge_id]
                if edge_id not in best or (distance, signal) < best[edge_id]:
                    best[edge_id] = (distance, signal)
                beyond = distance + edge.length
                if (
                    beyond < reach_m
                    and edge.from_node not in signals
                    and beyond < seen.get(edge.from_node, math.inf)
                ):
                    seen[edge.from_node] = beyond
                    queue.append((beyond, edge.from_node))
    result: dict[str, list[str]] = {signal: [] for signal in signals}
    for edge_id, (_, signal) in sorted(best.items()):
        result[signal].append(edge_id)
    return result


def load_growth(load: Sequence[int], warmup_s: int) -> float:
    """Mean load in the second half after the warm-up, over the first half."""
    after = load[warmup_s:]
    if len(after) < 2:
        raise ValueError("the run must last longer than the warm-up")
    middle = len(after) // 2
    first = fmean(after[:middle])
    if first == 0:
        raise ValueError("no traffic after the warm-up")
    return fmean(after[middle:]) / first


def cohort_metrics(
    departures: Mapping[str, float], tripinfo: str | Path, timeline: Timeline
) -> dict[str, Any]:
    """Delay and completion of the vehicles scheduled inside the window."""
    begin, end = timeline.window
    cohort = {v: t for v, t in departures.items() if begin <= t < end}
    if not cohort:
        raise ExperimentError("no vehicle is scheduled inside the measurement window")
    delays: list[float] = []
    travel: list[float] = []
    seen: set[str] = set()
    unfinished = 0
    for trip in ET.parse(tripinfo).getroot().iter("tripinfo"):
        vehicle = trip.get("id", "")
        if vehicle not in cohort:
            continue
        seen.add(vehicle)
        delays.append(float(trip.get("timeLoss", "nan")) + float(trip.get("departDelay", "nan")))
        if float(trip.get("arrival", "-1")) < 0:
            unfinished += 1
        else:
            travel.append(float(trip.get("duration", "nan")))
    waiting_outside = [timeline.end - t for v, t in cohort.items() if v not in seen]
    delays.extend(waiting_outside)
    if any(math.isnan(d) for d in delays):
        raise ExperimentError(f"tripinfo has missing delay values: {tripinfo}")
    ordered = sorted(delays)
    return {
        "cohort": len(cohort),
        "finished": len(travel),
        "unfinished": unfinished,
        "never_inserted": len(waiting_outside),
        "mean_delay_s": round(fmean(delays), 3),
        "p95_delay_s": round(ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)], 3),
        "mean_travel_time_finished_s": round(fmean(travel), 3) if travel else None,
    }


def run_once(
    *,
    net_path: str | Path,
    net: SumoNet,
    routes_path: str | Path,
    controller: Controller,
    signals: Sequence[str],
    timeline: Timeline,
    seed: int,
    workdir: str | Path,
    timing: SignalTiming,
    queue_reach_m: float = 150.0,
    time_to_teleport_s: float = 300.0,
    connect_timeout_s: float = 60.0,
) -> dict[str, Any]:
    """Run SUMO under ``controller`` and return the run's metrics."""
    traci = load_traci()
    errors = (traci.exceptions.TraCIException, traci.exceptions.FatalTraCIError, OSError)
    executable = find_sumo_executable()
    folder = Path(workdir).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    tripinfo, log_path = folder / "tripinfo.xml", folder / "sumo.log"
    tripinfo.write_text("", encoding="utf-8")  # a failed run must not reuse old output
    approaches = approach_edges(net, signals, queue_reach_m)
    watched = [e for edges in approaches.values() for e in edges]
    port = _free_port()
    command = [
        str(executable), "--net-file", str(Path(net_path).resolve()),
        "--route-files", str(Path(routes_path).resolve()),
        "--begin", "0", "--end", str(timeline.end), "--step-length", "1",
        "--seed", str(seed), "--time-to-teleport", f"{time_to_teleport_s:g}",
        "--tripinfo-output", str(tripinfo), "--tripinfo-output.write-unfinished", "true",
        "--no-step-log", "true", "--no-warnings", "true", "--remote-port", str(port),
    ]
    begin, end = timeline.window
    queue_sum: Counter[str] = Counter()
    queue_max: Counter[str] = Counter()
    arrived = teleports = collisions = 0
    load: list[int] = []
    monitor = SafetyMonitor(timing)
    started = time.perf_counter()
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            command, stdout=log, stderr=subprocess.STDOUT, env=_tool_environment(executable)
        )
        conn = None
        try:
            deadline = time.perf_counter() + connect_timeout_s
            while conn is None:
                try:
                    conn = traci.connect(port=port, numRetries=0)
                except errors:
                    if process.poll() is not None or time.perf_counter() > deadline:
                        raise ExperimentError(f"SUMO did not accept a connection; see {log_path}")
                    time.sleep(0.1)
            halting = traci.constants.LAST_STEP_VEHICLE_HALTING_NUMBER
            for edge in watched:
                conn.edge.subscribe(edge, (halting,))
            lights = traci.constants.TL_RED_YELLOW_GREEN_STATE
            for signal in signals:
                conn.trafficlight.subscribe(signal, (lights,))
            controller.start(conn, signals)
            for now in range(1, timeline.end + 1):
                conn.simulationStep()
                for signal, seen in conn.trafficlight.getAllSubscriptionResults().items():
                    monitor.observe(signal, seen[lights])
                load.append(conn.vehicle.getIDCount() + len(conn.simulation.getPendingVehicles()))
                controller.step(conn, float(now))
                if not begin < now <= end:
                    continue
                arrived += conn.simulation.getArrivedNumber()
                teleports += conn.simulation.getStartingTeleportNumber()
                collisions += conn.simulation.getCollidingVehiclesNumber()
                values = conn.edge.getAllSubscriptionResults()
                for signal, edges in approaches.items():
                    queue = sum(values[e][halting] for e in edges)
                    queue_sum[signal] += queue
                    queue_max[signal] = max(queue_max[signal], queue)
            conn.close()
            conn = None
            returncode = process.wait(timeout=60)
        except errors as exc:
            # traci's own classes cannot be unpickled by a worker pool's parent.
            raise ExperimentError(f"TraCI failed: {exc}; see {log_path}") from None
        finally:
            if conn is not None:
                try:
                    conn.close(False)
                except Exception:  # the original error matters more
                    pass
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
    if returncode != 0:
        raise ExperimentError(f"SUMO exited with code {returncode}; see {log_path}")

    departures = {vehicle: depart for vehicle, depart, _ in read_routes(routes_path)}
    per_signal = {
        s: {
            "mean_queue_veh": round(queue_sum[s] / timeline.measure_s, 3),
            "max_queue_veh": queue_max[s],
            "stage_starts": monitor.stage_starts[s],
        }
        for s in signals
    }
    return {
        **cohort_metrics(departures, tripinfo, timeline),
        "throughput_veh_h": round(arrived * 3600 / timeline.measure_s, 1),
        "mean_queue_veh": round(sum(queue_sum.values()) / timeline.measure_s, 3),
        "teleports": teleports,
        "collisions": collisions,
        "load_growth": round(load_growth(load, timeline.warmup_s), 3),
        "signal_violations": sum(monitor.violations.values()),
        "violation_kinds": dict(monitor.violations),
        "short_all_red": monitor.short_all_red,
        "per_signal": per_signal,
        "controller_plan": controller.describe() if hasattr(controller, "describe") else None,
        "wall_seconds": round(time.perf_counter() - started, 2),
    }


__all__ = [
    "ExperimentError",
    "Timeline",
    "approach_edges",
    "cohort_metrics",
    "load_growth",
    "run_once",
]
