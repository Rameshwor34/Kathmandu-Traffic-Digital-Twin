"""netconvert-based OSM -> SUMO conversion with left-hand traffic (M4).

Complements the project's own deterministic converter
(``traffic_twin.sumo.pipeline``), which never exercised the SUMO binary.
Discovery order for the netconvert executable: explicit argument,
``SUMO_HOME`` env var (``<SUMO_HOME>/bin/netconvert[.exe]``), the
``eclipse-sumo`` pip package inside the active venv, then PATH.

Conversion defaults (ADR 2026-12-10): ``--lefthand`` (Nepal drives on the
left) and ``--proj.utm`` (UTM zone auto-derived from lon/lat; Kathmandu is
zone 45N, EPSG:32645, matching ``traffic_twin.coords``). The resulting
``netOffset`` is parsed back and reported so the transform to EPSG:32645
stays exact and reversible.
"""

from __future__ import annotations

import copy
import importlib.util
import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any, Mapping, Sequence


class NetconvertError(RuntimeError):
    """Raised when netconvert cannot be found or fails."""


def sumo_home(explicit: str | Path | None = None) -> Path | None:
    """Locate the SUMO home directory (contains bin/, data/, tools/)."""
    if explicit:
        return Path(explicit)
    env = os.environ.get("SUMO_HOME")
    if env:
        return Path(env)
    # Locate the package without importing it: its __init__ points PROJ_LIB and
    # PROJ_DATA at SUMO's own database for the whole process, after which
    # rasterio can no longer resolve any EPSG code.
    try:
        spec = importlib.util.find_spec("sumo")
    except (ImportError, ValueError):
        return None
    if spec is None or not spec.origin:
        return None
    return Path(spec.origin).resolve().parent


def _tool_environment(executable: Path) -> dict[str, str]:
    """Environment for a SUMO child process, with SUMO's own PROJ data if bundled."""
    env = dict(os.environ)
    proj = executable.resolve().parent.parent / "data" / "proj"
    if proj.is_dir():
        env["PROJ_LIB"] = env["PROJ_DATA"] = str(proj)
    return env


def find_netconvert(explicit: str | Path | None = None, *, sumo_home_path: str | Path | None = None) -> Path | None:
    """Return the netconvert executable path, or None when SUMO is absent."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    home = sumo_home(sumo_home_path)
    if home is not None:
        candidates.append(home / "bin" / "netconvert.exe")
        candidates.append(home / "bin" / "netconvert")
    script_dir = Path(shutil.which("python") or "python").resolve().parent
    candidates.append(script_dir / "netconvert.exe")
    candidates.append(script_dir / "netconvert")
    which = shutil.which("netconvert")
    if which:
        candidates.append(Path(which))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def clip_osm_xml(
    input_path: str | Path,
    output_path: str | Path,
    *,
    bbox: tuple[float, float, float, float],
) -> dict[str, int]:
    """Clip an OSM XML file to ways touching bbox (min_lon, min_lat, max_lon, max_lat).

    Complete-way clipping: every node of a selected way is kept (ways may
    extend outside the bbox). Streaming parse; input is never modified.
    Returns counts: nodes_written, ways_written.
    """
    min_lon, min_lat, max_lon, max_lat = bbox
    nodes: dict[str, ET.Element] = {}
    ways: list[ET.Element] = []
    for _event, elem in ET.iterparse(input_path, events=("end",)):
        if elem.tag == "node":
            lat = float(elem.get("lat", "nan"))
            lon = float(elem.get("lon", "nan"))
            if min_lon <= lon <= max_lon and min_lat <= lat <= max_lat:
                nodes[elem.get("id", "")] = copy.deepcopy(elem)
            elem.clear()
        elif elem.tag == "way":
            if any(nd.get("ref") in nodes for nd in elem.findall("nd")):
                ways.append(elem)
            else:
                elem.clear()

    needed = set(nodes)
    for way in ways:
        for nd in way.findall("nd"):
            needed.add(nd.get("ref", ""))
    # Second pass only if some needed nodes sat outside their own bbox test
    # (complete ways): collect them from a fresh streaming pass.
    missing = needed - set(nodes)
    if missing:
        for _event, elem in ET.iterparse(input_path, events=("end",)):
            if elem.tag == "node" and elem.get("id") in missing:
                nodes[elem.get("id", "")] = copy.deepcopy(elem)
                missing.discard(elem.get("id"))
                if not missing:
                    break
            elem.clear()

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    root = ET.Element("osm", {"version": "0.6", "generator": "traffic_twin.sumo.netconvert.clip"})
    for node_id in sorted(nodes, key=lambda v: (len(v), v)):
        root.append(nodes[node_id])
    for way in ways:
        root.append(way)
    ET.ElementTree(root).write(destination, encoding="utf-8", xml_declaration=True)
    return {"nodes_written": len(nodes), "ways_written": len(ways)}


def run_netconvert(
    osm_xml: str | Path,
    output_net: str | Path,
    *,
    lefthand: bool = True,
    netconvert: str | Path | None = None,
    extra_args: Sequence[str] = (),
    timeout_s: int = 600,
) -> dict[str, Any]:
    """Run netconvert on an OSM XML file. Returns command + captured output tail."""
    executable = find_netconvert(netconvert)
    if executable is None:
        raise NetconvertError("netconvert not found (set SUMO_HOME, install eclipse-sumo, or pass explicit path)")
    destination = Path(output_net)
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(executable),
        "--osm-files", str(osm_xml),
        "--proj.utm",
        *(["--lefthand"] if lefthand else []),
        *extra_args,
        "-o", str(destination),
    ]
    completed = subprocess.run(
        command, capture_output=True, text=True, timeout=timeout_s, check=False,
        env=_tool_environment(executable),
    )
    result = {
        "command": command,
        "returncode": completed.returncode,
        "lefthand": lefthand,
        "stdout_tail": completed.stdout[-2000:],
        "stderr_tail": completed.stderr[-2000:],
        "output_exists": destination.is_file(),
    }
    if completed.returncode != 0 or not destination.is_file():
        raise NetconvertError(
            f"netconvert failed rc={completed.returncode}: {completed.stderr[-500:]}"
        )
    return result


def patch_network(
    net: str | Path,
    output_net: str | Path,
    *,
    node_file: str | Path | None = None,
    edge_file: str | Path | None = None,
    connection_file: str | Path | None = None,
    netconvert: str | Path | None = None,
    timeout_s: int = 600,
) -> None:
    """Apply node (junction joins), edge (permissions) and connection (lane use) patches to a finished net.

    A separate pass, because nodes loaded together with OSM input are placed
    before the projection and end up far outside the network.
    """
    executable = find_netconvert(netconvert)
    if executable is None:
        raise NetconvertError("netconvert not found (set SUMO_HOME or install eclipse-sumo)")
    destination = Path(output_net)
    destination.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [
            str(executable), "--sumo-net-file", str(net),
            *(["--node-files", str(node_file)] if node_file else []),
            *(["--edge-files", str(edge_file)] if edge_file else []),
            *(["--connection-files", str(connection_file)] if connection_file else []),
            "--offset.disable-normalization", "true", "-o", str(destination),
        ],
        capture_output=True, text=True, timeout=timeout_s, check=False,
        env=_tool_environment(executable),
    )
    if completed.returncode != 0 or not destination.is_file():
        raise NetconvertError(
            f"netconvert failed rc={completed.returncode}: {completed.stderr[-500:]}"
        )


def strip_generation_header(net_path: str | Path) -> None:
    """Remove netconvert's header comment and CRs, so equal inputs give equal bytes.

    The comment holds a time stamp and absolute paths, which differ on every run
    and machine. The build manifest records the same facts.
    """
    path = Path(net_path)
    data = path.read_bytes().replace(b"\r\n", b"\n")
    start, end = data.find(b"<!-- generated on"), data.find(b"-->")
    if start == -1 or end == -1 or start > data.find(b"<net"):
        raise NetconvertError(f"no netconvert header found in {path}")
    path.write_bytes(data[:start].rstrip() + b"\n" + data[end + 3 :].lstrip())


def parse_net_summary(net_path: str | Path) -> dict[str, Any]:
    """Parse counts, junction types, TLS logics and location offset from a .net.xml."""
    tree = ET.parse(net_path)
    root = tree.getroot()
    junction_types: Counter[str] = Counter()
    for junction in root.iter("junction"):
        junction_types[junction.get("type", "?")] += 1
    location = root.find("location")
    offset_xy: tuple[float, float] | None = None
    proj_parameter: str | None = None
    if location is not None:
        raw = (location.get("netOffset") or "").replace(",", " ").split()
        if len(raw) == 2:
            offset_xy = (float(raw[0]), float(raw[1]))
        proj_parameter = location.get("projParameter")
    lefthand_attr = (root.get("lefthand") or "").strip().lower()
    return {
        "junctions": sum(junction_types.values()),
        "junction_types": dict(sorted(junction_types.items())),
        "edges": len(root.findall("./edge")),
        "connections": len(root.findall("./connection")),
        "tl_logics": len(root.findall("./tlLogic")),
        "net_offset_xy": list(offset_xy) if offset_xy else None,
        "proj_parameter": proj_parameter,
        # netconvert writes lefthand="true" only for left-hand nets; absent/false = right-hand.
        "lefthand": lefthand_attr == "true",
    }


__all__ = [
    "NetconvertError",
    "clip_osm_xml",
    "find_netconvert",
    "parse_net_summary",
    "patch_network",
    "run_netconvert",
    "strip_generation_header",
    "sumo_home",
]
