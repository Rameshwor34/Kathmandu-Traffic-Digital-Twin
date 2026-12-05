"""Controlled SUMO execution interface and result ingestion.

The interface, the guards and the result schema exist and are tested. What has
**not** happened is a simulation: SUMO is not installed on this machine, so
``run_simulation`` returns ``NOT_RUN`` with the reason recorded, and no metric is
filled in.

The result type refuses to hold measurements unless a run completed, so a report
cannot accidentally present fixture data as a simulation result.
"""

from __future__ import annotations

import math
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from traffic_twin.sumo.compatibility import (
    SimulatorCompatibility,
    ToolAvailability,
    probe_environment,
)
from traffic_twin.sumo.simulation_config import SimulationConfig, SimulationConfigError

STATUS_COMPLETED = "COMPLETED"
STATUS_NOT_RUN = "NOT_RUN"
STATUS_FAILED = "FAILED"
STATUS_TIMED_OUT = "TIMED_OUT"
STATUSES = (STATUS_COMPLETED, STATUS_NOT_RUN, STATUS_FAILED, STATUS_TIMED_OUT)


class RunnerError(RuntimeError):
    """Raised when a run is requested with unusable inputs."""


@dataclass(frozen=True)
class SimulationResult:
    """The outcome of one run attempt, and its metrics only if it really ran."""

    status: str
    executed: bool
    reason: str | None = None
    exit_code: int | None = None
    duration_seconds: float | None = None
    command: tuple[str, ...] = ()
    stdout: str = ""
    stderr: str = ""
    metrics: Mapping[str, Any] | None = None
    metrics_source: str | None = None
    config_fingerprint: str | None = None
    simulator_version: str | None = None
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise RunnerError(f"unknown simulation status: {self.status!r}")
        if self.status != STATUS_COMPLETED:
            if self.metrics is not None:
                raise RunnerError(
                    "metrics may only be recorded for a completed simulation"
                )
        if self.status == STATUS_COMPLETED and self.metrics is None:
            raise RunnerError("a completed simulation must record its metrics")
        if self.status == STATUS_COMPLETED and not self.metrics_source:
            raise RunnerError("a completed simulation must name its metrics source")
        if self.status == STATUS_COMPLETED and not self.command:
            raise RunnerError("a completed simulation must record the command it ran")

    @property
    def is_simulation_result(self) -> bool:
        return self.status == STATUS_COMPLETED

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "executed": self.executed,
            "reason": self.reason,
            "exit_code": self.exit_code,
            "duration_seconds": self.duration_seconds,
            "command": list(self.command),
            "metrics": None if self.metrics is None else dict(self.metrics),
            "metrics_source": self.metrics_source,
            "config_fingerprint": self.config_fingerprint,
            "simulator_version": self.simulator_version,
            "provenance": {str(key): self.provenance[key] for key in sorted(self.provenance)},
        }


def _not_run(reason: str, *, config: SimulationConfig | None, version: str | None) -> SimulationResult:
    return SimulationResult(
        status=STATUS_NOT_RUN,
        executed=False,
        reason=reason,
        config_fingerprint=None if config is None else config.fingerprint(),
        simulator_version=version,
        provenance={"simulation": "not run", "reason": reason},
    )


def ingest_tripinfo(path: Path) -> dict[str, float | int]:
    """Summarise a SUMO tripinfo output file.

    Only called on a file produced by a completed run, or by a test fixture that is
    labelled as one. Empty input is an error, not a zero result.
    """
    target = Path(path)
    try:
        root = ET.parse(target).getroot()
    except (OSError, ET.ParseError) as exc:
        raise RunnerError(f"could not read tripinfo output at {target}: {exc}") from exc

    durations: list[float] = []
    waiting: list[float] = []
    time_loss: list[float] = []
    for trip in root.findall("tripinfo"):
        try:
            durations.append(float(trip.get("duration")))  # type: ignore[arg-type]
            waiting.append(float(trip.get("waitingTime") or 0.0))
            time_loss.append(float(trip.get("timeLoss") or 0.0))
        except (TypeError, ValueError) as exc:
            raise RunnerError(f"malformed tripinfo entry in {target}: {exc}") from exc

    if not durations:
        raise RunnerError(f"tripinfo output at {target} contains no completed trips")

    count = len(durations)
    return {
        "vehicle_count": count,
        "mean_travel_time": round(sum(durations) / count, 3),
        "mean_waiting_time": round(sum(waiting) / count, 3),
        "mean_time_loss": round(sum(time_loss) / count, 3),
        "total_travel_time": round(sum(durations), 3),
    }


def _resolve_sumo(
    compatibility: SimulatorCompatibility, sumo_executable: Path | None
) -> Path:
    if sumo_executable is not None:
        candidate = Path(sumo_executable)
        if not candidate.is_file():
            raise RunnerError(f"explicit SUMO executable does not exist: {candidate}")
        return candidate
    tool: ToolAvailability | None = compatibility.tool("sumo")
    if tool is None or tool.path is None:
        raise RunnerError("no SUMO executable could be resolved")
    return Path(tool.path)


def run_simulation(
    config: SimulationConfig,
    *,
    compatibility: SimulatorCompatibility | None = None,
    sumo_executable: Path | None = None,
    config_path: Path | None = None,
    timeout: float = 600.0,
    workdir: Path | None = None,
) -> SimulationResult:
    """Attempt one simulation, or record precisely why it could not run."""
    if not isinstance(config, SimulationConfig):
        raise RunnerError("run_simulation requires a SimulationConfig")
    if timeout <= 0 or not math.isfinite(timeout):
        raise RunnerError("timeout must be finite and positive")

    environment = compatibility if compatibility is not None else probe_environment()
    version = None
    sumo_tool = environment.tool("sumo")
    if sumo_tool is not None:
        version = sumo_tool.version

    if not environment.simulation_available:
        return _not_run(
            "SUMO is not available in this environment: "
            + (" ".join(environment.notes) or f"status {environment.status}"),
            config=config,
            version=version,
        )

    try:
        config.require_inputs()
    except SimulationConfigError as exc:
        raise RunnerError(str(exc)) from exc

    executable = _resolve_sumo(environment, sumo_executable)
    if config_path is None:
        raise RunnerError(
            "config_path is required: the runner executes a written .sumocfg rather "
            "than assembling arguments inline"
        )
    if not Path(config_path).is_file():
        raise RunnerError(f"simulation config file does not exist: {config_path}")

    command = (str(executable), "-c", str(config_path))
    cwd = Path(workdir) if workdir is not None else Path(config_path).parent
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            list(command),
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - started
        return SimulationResult(
            status=STATUS_TIMED_OUT,
            executed=True,
            reason=f"simulation exceeded the {timeout:g}s timeout and was terminated",
            command=tuple(command),
            duration_seconds=round(elapsed, 3),
            stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
            stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
            config_fingerprint=config.fingerprint(),
            simulator_version=version,
        )
    except OSError as exc:
        raise RunnerError(f"could not start SUMO at {executable}: {exc}") from exc

    elapsed = time.perf_counter() - started
    if completed.returncode != 0:
        return SimulationResult(
            status=STATUS_FAILED,
            executed=True,
            reason=f"SUMO exited with code {completed.returncode}",
            exit_code=completed.returncode,
            command=tuple(command),
            duration_seconds=round(elapsed, 3),
            stdout=completed.stdout or "",
            stderr=completed.stderr or "",
            config_fingerprint=config.fingerprint(),
            simulator_version=version,
        )

    tripinfo_name = config.outputs.get("tripinfo-output")
    if tripinfo_name is None:
        raise RunnerError("a completed run needs a configured tripinfo-output to ingest")
    tripinfo_path = (cwd / tripinfo_name) if not Path(tripinfo_name).is_absolute() else Path(tripinfo_name)
    metrics = ingest_tripinfo(tripinfo_path)

    return SimulationResult(
        status=STATUS_COMPLETED,
        executed=True,
        exit_code=0,
        command=tuple(command),
        duration_seconds=round(elapsed, 3),
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
        metrics=metrics,
        metrics_source=str(tripinfo_path),
        config_fingerprint=config.fingerprint(),
        simulator_version=version,
        provenance={
            "simulation": "executed",
            "metrics_are_simulated": True,
            "note": (
                "Simulated output. These are model results under synthetic demand, "
                "not observed Kathmandu traffic."
            ),
        },
    )


__all__ = [
    "RunnerError",
    "STATUSES",
    "STATUS_COMPLETED",
    "STATUS_FAILED",
    "STATUS_NOT_RUN",
    "STATUS_TIMED_OUT",
    "SimulationResult",
    "ingest_tripinfo",
    "run_simulation",
]
