"""TraCI stepped execution with recorded vehicle frames (M7).

SUMO is launched headless with ``--remote-port`` as a managed subprocess so
its working set can be polled (same psapi approach as the M5 smoke runner)
while this process drives it through TraCI. ``iter_traci_frames`` is the
core generator: it yields one v0 frame dict per recorded step —

    {"protocol": "traffic-twin-frame", "version": 0, "t": <s>,
     "vehicles": [{"id", "type", "edge", "lane", "x", "y", "speed", "angle"}]}

— live, as the simulation steps. ``run_traci_scenario`` consumes the same
generator and writes the frames to JSONL (M7 behaviour, unchanged).
Coordinates are raw SUMO net coordinates (the net's ``netOffset`` converts
them to EPSG:32645 metres; see the M4 ADR). The M8 protocol's live source
(`traffic_twin.protocol.live_source`) converts these frames on the fly.
Nothing here fabricates traffic: every vehicle state comes from the
running SUMO process under the supplied (synthetic) route file.
"""

from __future__ import annotations

import json
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Iterator, Sequence

from traffic_twin.sumo.netconvert import sumo_home
from traffic_twin.sumo.smoke import _working_set_bytes

FRAME_PROTOCOL = "traffic-twin-frame"
FRAME_VERSION = 0
MEMORY_METHOD = (
    "peak polled Windows working set (psapi GetProcessMemoryInfo, sampled each step); "
    "None = unavailable on this platform"
)


class TraciRunnerError(RuntimeError):
    """Raised when TraCI cannot be loaded or a stepped run fails."""


def load_traci():
    """Import traci, appending the eclipse-sumo tools dir to sys.path if needed."""
    try:
        import traci

        return traci
    except ImportError:
        home = sumo_home()
        if home is not None:
            import sys

            tools = str(home / "tools")
            if tools not in sys.path:
                sys.path.insert(0, tools)
            try:
                import traci

                return traci
            except ImportError as exc:
                raise TraciRunnerError(
                    f"traci not importable even with {tools} on sys.path: {exc}"
                ) from exc
        raise TraciRunnerError("traci not importable (install eclipse-sumo into .venv)")


def traci_available() -> bool:
    try:
        load_traci()
        return True
    except TraciRunnerError:
        return False


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def build_frame(t: float, vehicles: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Build one v0 frame dict with vehicles sorted by id (deterministic)."""
    return {
        "protocol": FRAME_PROTOCOL,
        "version": FRAME_VERSION,
        "t": round(float(t), 3),
        "vehicles": [dict(v) for v in sorted(vehicles, key=lambda item: item["id"])],
    }


def _vehicle_state(conn: Any, vehicle_id: str) -> dict[str, Any]:
    x, y = conn.vehicle.getPosition(vehicle_id)
    return {
        "id": vehicle_id,
        "type": conn.vehicle.getTypeID(vehicle_id),
        "edge": conn.vehicle.getRoadID(vehicle_id),
        "lane": int(conn.vehicle.getLaneIndex(vehicle_id)),
        "x": round(float(x), 3),
        "y": round(float(y), 3),
        "speed": round(float(conn.vehicle.getSpeed(vehicle_id)), 3),
        "angle": round(float(conn.vehicle.getAngle(vehicle_id)), 3),
    }


def iter_traci_frames(
    *,
    sumo_executable: str | Path,
    network_path: str | Path,
    routes_path: str | Path,
    tripinfo_path: str | Path,
    begin: float = 0.0,
    end: float = 600.0,
    step_length: float = 1.0,
    seed: int = 42,
    frame_stride_steps: int = 5,
    connect_timeout_s: float = 60.0,
    stats: dict[str, Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield v0 vehicle frames live from a TraCI-stepped SUMO process.

    If ``stats`` is given it is populated (in a ``finally`` block, so it is
    filled even on early consumer exit) with command, returncode, wall
    seconds, steps, frames yielded, arrived count and peak working set.
    The SUMO subprocess and TraCI connection are always cleaned up,
    including when the consumer stops iterating early.
    """
    traci = load_traci()
    if frame_stride_steps < 1:
        raise TraciRunnerError("frame_stride_steps must be >= 1")
    if end <= begin:
        raise TraciRunnerError("end must be after begin")
    for label, path in (("network", network_path), ("routes", routes_path)):
        if not Path(path).is_file():
            raise TraciRunnerError(f"{label} file does not exist: {path}")

    tripinfo_path = Path(tripinfo_path)
    tripinfo_path.parent.mkdir(parents=True, exist_ok=True)

    port = _free_port()
    command = [
        str(sumo_executable),
        "-n", str(network_path),
        "-r", str(routes_path),
        "--begin", f"{begin:g}",
        "--end", f"{end:g}",
        "--step-length", f"{step_length:g}",
        "--seed", str(seed),
        "--remote-port", str(port),
        "--tripinfo-output", str(tripinfo_path),
        "--no-step-log",
    ]
    started = time.perf_counter()
    process = subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    connected = False
    conn = None
    steps = 0
    frames_yielded = 0
    arrived: set[str] = set()
    peak = 0
    try:
        deadline = time.perf_counter() + connect_timeout_s
        while True:
            try:
                conn = traci.connect(port=port, numRetries=1)
                connected = True
                break
            except Exception:
                if process.poll() is not None:
                    raise TraciRunnerError(
                        f"SUMO exited early with code {process.returncode} before TraCI connected"
                    )
                if time.perf_counter() > deadline:
                    raise TraciRunnerError(
                        f"TraCI connect to port {port} timed out after {connect_timeout_s:g}s"
                    )
                time.sleep(0.2)

        conn.simulationStep()
        steps += 1
        while conn.simulation.getMinExpectedNumber() > 0:
            if steps % frame_stride_steps == 0:
                vehicles = [_vehicle_state(conn, vid) for vid in conn.vehicle.getIDList()]
                frames_yielded += 1
                yield build_frame(conn.simulation.getTime(), vehicles)
            arrived.update(conn.simulation.getArrivedIDList())
            current = _working_set_bytes(process.pid)
            if current is not None:
                peak = max(peak, current)
            conn.simulationStep()
            steps += 1
            if conn.simulation.getTime() >= end:
                break
        arrived.update(conn.simulation.getArrivedIDList())
    finally:
        if connected:
            try:
                conn.close()
            except Exception:
                pass
            # Grace period: a clean TraCI close makes SUMO exit 0 by itself.
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
        if stats is not None:
            wall = time.perf_counter() - started
            stats.update({
                "command": command,
                "returncode": process.returncode,
                "wall_seconds": round(wall, 3),
                "steps": steps,
                "steps_per_second": round(steps / wall, 3) if wall > 0 else None,
                "frames_written": frames_yielded,
                "arrived_count": len(arrived),
                "peak_working_set_bytes": peak if peak > 0 else None,
                "memory_method": MEMORY_METHOD,
            })


def run_traci_scenario(
    *,
    sumo_executable: str | Path,
    network_path: str | Path,
    routes_path: str | Path,
    frames_path: str | Path,
    tripinfo_path: str | Path,
    begin: float = 0.0,
    end: float = 600.0,
    step_length: float = 1.0,
    seed: int = 42,
    frame_stride_steps: int = 5,
    connect_timeout_s: float = 60.0,
) -> dict[str, Any]:
    """Step a scenario through TraCI, recording vehicle frames to JSONL.

    Consumes ``iter_traci_frames`` and writes each frame as one JSON line.
    Returns measured wall time, step rate, peak SUMO working set (bytes,
    Windows psapi polling each step; None elsewhere), frame/step counts and
    the number of vehicles that arrived.
    """
    frames_path = Path(frames_path)
    frames_path.parent.mkdir(parents=True, exist_ok=True)
    stats: dict[str, Any] = {}
    with frames_path.open("w", encoding="utf-8") as frames_out:
        for frame in iter_traci_frames(
            sumo_executable=sumo_executable,
            network_path=network_path,
            routes_path=routes_path,
            tripinfo_path=tripinfo_path,
            begin=begin,
            end=end,
            step_length=step_length,
            seed=seed,
            frame_stride_steps=frame_stride_steps,
            connect_timeout_s=connect_timeout_s,
            stats=stats,
        ):
            frames_out.write(json.dumps(frame) + "\n")

    return {
        "command": stats["command"],
        "returncode": stats["returncode"],
        "wall_seconds": stats["wall_seconds"],
        "steps": stats["steps"],
        "steps_per_second": stats["steps_per_second"],
        "frames_written": stats["frames_written"],
        "frames_path": str(frames_path),
        "frames_bytes": frames_path.stat().st_size if frames_path.is_file() else 0,
        "arrived_count": stats["arrived_count"],
        "peak_working_set_bytes": stats["peak_working_set_bytes"],
        "memory_method": stats["memory_method"],
    }


__all__ = [
    "FRAME_PROTOCOL",
    "FRAME_VERSION",
    "MEMORY_METHOD",
    "TraciRunnerError",
    "build_frame",
    "iter_traci_frames",
    "load_traci",
    "run_traci_scenario",
    "traci_available",
]
