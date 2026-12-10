"""Headless SUMO smoke-run helpers (M5).

A smoke run proves the converted network loads and steps in the real SUMO
binary with a minimal SYNTHETIC route set. It is not a demand model and
produces no traffic findings. ``run_sumo_timed`` uses ``Popen`` (unlike
``runner.run_simulation`` which uses ``subprocess.run``) so the child
process working set can be polled for a measured peak-memory figure;
tripinfo ingestion still goes through ``runner.ingest_tripinfo``.
"""

from __future__ import annotations

import subprocess
import time
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Sequence

from traffic_twin.sumo.netconvert import sumo_home


class SmokeError(RuntimeError):
    """Raised when a smoke route/run cannot be built or measured."""


def find_sumo_executable(explicit: str | Path | None = None) -> Path:
    """Locate sumo.exe/sumo (explicit path, SUMO_HOME bin, or venv Scripts)."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    home = sumo_home()
    if home is not None:
        candidates.append(home / "bin" / "sumo.exe")
        candidates.append(home / "bin" / "sumo")
    import shutil
    import sys

    scripts = Path(sys.executable).resolve().parent
    candidates.append(scripts / "sumo.exe")
    candidates.append(scripts / "sumo")
    which = shutil.which("sumo")
    if which:
        candidates.append(Path(which))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SmokeError("sumo executable not found (install eclipse-sumo into .venv)")


def _passenger_ok(edge: ET.Element) -> bool:
    for lane in edge.findall("lane"):
        allow = (lane.get("allow") or "").split()
        disallow = (lane.get("disallow") or "").split()
        if allow and "passenger" not in allow:
            continue
        if "passenger" in disallow:
            continue
        return True
    return False


def passenger_adjacency(net_path: str | Path) -> dict[str, tuple[str, ...]]:
    """Map each passenger-allowed edge id to its sorted successor edge ids.

    Internal (':') edges and edges with no passenger-allowed lane (e.g.
    pedestrian-only service lanes in netconvert output) are excluded.
    """
    root = ET.parse(net_path).getroot()
    allowed = {
        e.get("id", "")
        for e in root.findall("./edge")
        if not e.get("id", "").startswith(":") and _passenger_ok(e)
    }
    adjacency: dict[str, set[str]] = defaultdict(set)
    for conn in root.findall("./connection"):
        src, dst = conn.get("from", ""), conn.get("to", "")
        if src in allowed and dst in allowed:
            adjacency[src].add(dst)
    return {edge_id: tuple(sorted(adjacency.get(edge_id, ()))) for edge_id in sorted(allowed)}


def find_edge_path(net_path: str | Path, *, path_length: int = 3) -> list[str]:
    """Find a deterministic connected edge path of ``path_length`` edges.

    BFS over connection adjacency (internal ':' edges excluded), starting
    from the lexicographically smallest edge id; neighbours visited in
    sorted order, so the result is reproducible for a given net file.
    """
    adjacency_map = passenger_adjacency(net_path)
    edge_ids = sorted(adjacency_map)
    adjacency = {k: set(v) for k, v in adjacency_map.items()}
    if not edge_ids:
        raise SmokeError(f"no edges in net file: {net_path}")
    for start in edge_ids:
        queue: deque[tuple[str, tuple[str, ...]]] = deque([(start, (start,))])
        visited = {start}
        while queue:
            current, path = queue.popleft()
            if len(path) == path_length:
                return list(path)
            for nxt in sorted(adjacency.get(current, ())):
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append((nxt, (*path, nxt)))
    raise SmokeError(f"no connected path of length {path_length} in {net_path}")


def build_routes_xml(
    edge_path: Sequence[str],
    *,
    n_vehicles: int = 5,
    depart_interval_s: float = 2.0,
    vtype_id: str = "smoke_car",
) -> str:
    """Render a minimal synthetic smoke route file (NOT a demand model)."""
    if n_vehicles <= 0:
        raise SmokeError("n_vehicles must be positive")
    root = ET.Element("routes")
    ET.SubElement(
        root, "vType",
        {"id": vtype_id, "accel": "2.5", "decel": "4.5", "sigma": "0.0",
         "length": "4.5", "minGap": "2.5", "maxSpeed": "13.9", "color": "1,0,0"},
    )
    ET.SubElement(root, "route", {"id": "smoke_route", "edges": " ".join(edge_path)})
    for index in range(n_vehicles):
        ET.SubElement(
            root, "vehicle",
            {"id": f"smoke_{index}", "type": vtype_id, "route": "smoke_route",
             "depart": f"{index * depart_interval_s:g}", "departLane": "0"},
        )
    ET.indent(root, space="    ")
    return ET.tostring(root, encoding="unicode") + "\n"


def _working_set_bytes(pid: int) -> int | None:
    """Current working set of a Windows process via psapi (None elsewhere)."""
    try:
        import ctypes
        from ctypes import wintypes
    except Exception:
        return None

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    try:
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        handle = kernel32.OpenProcess(0x0010 | 0x0400, False, pid)
        if not handle:
            return None
        try:
            counters = ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(counters)
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return int(counters.WorkingSetSize)
            return None
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return None


def run_sumo_timed(
    command: Sequence[str],
    *,
    cwd: str | Path,
    timeout_s: float = 600.0,
    poll_interval_s: float = 0.05,
) -> dict[str, Any]:
    """Run SUMO headless, measuring wall time and peak working set (bytes).

    Stdout/stderr go to temp files inside cwd (avoids pipe deadlock on
    verbose nets); only tails are returned.
    """
    workdir = Path(cwd)
    workdir.mkdir(parents=True, exist_ok=True)
    stdout_path = workdir / ".smoke_stdout.log"
    stderr_path = workdir / ".smoke_stderr.log"
    started = time.perf_counter()
    peak = 0
    timed_out = False
    returncode: int | None = None
    with stdout_path.open("w", encoding="utf-8") as out, stderr_path.open("w", encoding="utf-8") as err:
        process = subprocess.Popen(list(command), cwd=str(workdir), stdout=out, stderr=err)
        while True:
            current = _working_set_bytes(process.pid)
            if current is not None:
                peak = max(peak, current)
            returncode = process.poll()
            if returncode is not None:
                break
            if time.perf_counter() - started > timeout_s:
                timed_out = True
                process.kill()
                returncode = process.wait()
                break
            time.sleep(poll_interval_s)
    wall = time.perf_counter() - started

    def _tail(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")[-2000:]
        except OSError:
            return ""

    return {
        "command": list(command),
        "returncode": returncode,
        "timed_out": timed_out,
        "wall_seconds": round(wall, 3),
        "peak_working_set_bytes": peak if peak > 0 else None,
        "stdout_tail": _tail(stdout_path),
        "stderr_tail": _tail(stderr_path),
    }


__all__ = [
    "SmokeError",
    "build_routes_xml",
    "find_edge_path",
    "find_sumo_executable",
    "passenger_adjacency",
    "run_sumo_timed",
]
