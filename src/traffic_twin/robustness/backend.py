"""In-process SUMO run with the measurements of ``experiments.runner.run_once``.

``run_once`` drives SUMO through a TraCI socket, which dominates the run time. This
version loads libsumo in the worker process. It must return the same metrics, and the
equivalence check (scripts/run_robustness.py check) compares it with published S8 runs.
"""

from __future__ import annotations

import gzip
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Mapping, Sequence

from traffic_twin.experiments.controllers import Controller
from traffic_twin.experiments.demand import read_routes
from traffic_twin.experiments.runner import (
    ExperimentError,
    Timeline,
    cohort_metrics,
    load_growth,
)
from traffic_twin.experiments.signals import SafetyMonitor, SignalTiming

SUMO_VERSION = "SUMO 1.29.0"


def load_libsumo():
    import libsumo

    if libsumo.getVersion()[1] != SUMO_VERSION:
        raise ExperimentError(f"need {SUMO_VERSION}, found {libsumo.getVersion()[1]}")
    return libsumo


class _TrafficLight:
    """libsumo's Logic takes no parameter mapping in its constructor, unlike traci's."""

    def __init__(self, domain: Any) -> None:
        self._domain = domain
        self.Phase = domain.Phase

    def __getattr__(self, name: str) -> Any:
        return getattr(self._domain, name)

    def Logic(self, program: str, kind: int, start: int, phases: Sequence[Any],  # noqa: N802
              parameters: Mapping[str, str]) -> Any:
        logic = self._domain.Logic(program, kind, start, phases)
        logic.subParameter = dict(parameters)
        return logic


def run_inprocess(
    *,
    net_path: str | Path,
    routes_path: str | Path,
    controller: Controller,
    approaches: Mapping[str, Sequence[str]],
    signals: Sequence[str],
    timeline: Timeline,
    seed: int,
    workdir: str | Path,
    timing: SignalTiming,
    time_to_teleport_s: float = 300.0,
) -> dict[str, Any]:
    """Run one episode. ``approaches`` are the queue edges of ``approach_edges``."""
    sim = load_libsumo()
    folder = Path(workdir)
    folder.mkdir(parents=True, exist_ok=True)
    tripinfo, log = folder / "tripinfo.xml", folder / "sumo.log"
    log.write_text("", encoding="utf-8")
    begin, end = timeline.window
    queue_sum: Counter[str] = Counter()
    arrived = teleports = collisions = 0
    load: list[int] = []
    monitor = SafetyMonitor(timing)
    conn = SimpleNamespace(trafficlight=_TrafficLight(sim.trafficlight), edge=sim.edge,
                           vehicle=sim.vehicle, simulation=sim.simulation)
    try:
        sim.start([
            "sumo", "--net-file", str(net_path), "--route-files", str(routes_path),
            "--begin", "0", "--end", str(timeline.end), "--step-length", "1",
            "--seed", str(seed), "--time-to-teleport", f"{time_to_teleport_s:g}",
            "--tripinfo-output", str(tripinfo), "--tripinfo-output.write-unfinished", "true",
            "--no-step-log", "true", "--error-log", str(log),
        ])
        controller.start(conn, signals)
        for now in range(1, timeline.end + 1):
            sim.simulationStep()
            for signal in signals:
                monitor.observe(signal, sim.trafficlight.getRedYellowGreenState(signal))
            load.append(sim.vehicle.getIDCount() + len(sim.simulation.getPendingVehicles()))
            if begin < now <= end:
                # Read before the controller acts, as the subscription results are.
                arrived += sim.simulation.getArrivedNumber()
                teleports += sim.simulation.getStartingTeleportNumber()
                collisions += sim.simulation.getCollidingVehiclesNumber()
                for signal, edges in approaches.items():
                    queue_sum[signal] += sum(sim.edge.getLastStepHaltingNumber(e) for e in edges)
            controller.step(conn, float(now))
    except (sim.TraCIException, sim.FatalTraCIError) as exc:
        raise ExperimentError(f"libsumo failed: {exc}; see {log}") from None
    finally:
        sim.close()

    departures = {vehicle: depart for vehicle, depart, _ in read_routes(routes_path)}
    metrics = {
        **cohort_metrics(departures, tripinfo, timeline),
        "throughput_veh_h": round(arrived * 3600 / timeline.measure_s, 1),
        "mean_queue_veh": round(sum(queue_sum.values()) / timeline.measure_s, 3),
        "teleports": teleports,
        "collisions": collisions,
        "load_growth": round(load_growth(load, timeline.warmup_s), 3),
        "signal_violations": sum(monitor.violations.values()),
        "short_all_red": monitor.short_all_red,
    }
    with tripinfo.open("rb") as raw, gzip.GzipFile(
            folder / "tripinfo.xml.gz", "wb", compresslevel=6, mtime=0) as packed:
        shutil.copyfileobj(raw, packed)
    tripinfo.unlink()
    return metrics


__all__ = ["SUMO_VERSION", "load_libsumo", "run_inprocess"]
