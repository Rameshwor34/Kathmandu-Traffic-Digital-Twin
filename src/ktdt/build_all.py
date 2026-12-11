"""Resumable, idempotent, cache-keyed corpus build (directive v2 §6, M10 skeleton).

Usage:
  python -m ktdt.build_all --target-gb 56 [--force]

Stages are registered below as they land per milestone. A stage is skipped
when its cache marker in .ktdt_cache/ matches the hash of its declared
inputs (and --force is not given); otherwise it runs and rewrites the
marker. Stages that are not implemented yet are reported as PENDING and
never counted as done.

M10 stages: storage_report, sumo_verify, protocol_goldens.
Later stages (M11 valley net, M12 sims, M13 terrain/imagery, ...) are
added to STAGES as their milestones land; each must be a documented,
re-runnable command (directive §5a).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

CACHE_DIR = ROOT / ".ktdt_cache"


def _hash_inputs(paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.as_posix().encode("utf-8"))
        if path.is_file():
            digest.update(path.read_bytes())
        else:
            digest.update(b"<missing>")
    return digest.hexdigest()


def _load_script(name: str):
    script = ROOT / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_ktdt_{name}", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"_ktdt_{name}"] = module
    spec.loader.exec_module(module)
    return module


def stage_storage_report() -> None:
    module = _load_script("storage_report")
    rc = module.main([])
    if rc != 0:
        raise RuntimeError(f"storage_report exited {rc}")


def stage_sumo_verify() -> None:
    from traffic_twin.sumo.smoke import find_sumo_executable

    executable = find_sumo_executable()
    print(f"sumo executable: {executable}")


def stage_protocol_goldens() -> None:
    module = _load_script("generate_protocol_goldens")
    rc = module.main([])
    if rc != 0:
        raise RuntimeError(f"generate_protocol_goldens exited {rc}")


STAGES: list[tuple[str, Callable[[], None], list[Path], str]] = [
    (
        "storage_report",
        stage_storage_report,
        [ROOT / "scripts" / "storage_report.py", ROOT / "data" / "provenance.json"],
        "M10",
    ),
    (
        "sumo_verify",
        stage_sumo_verify,
        [ROOT / "src" / "traffic_twin" / "sumo" / "smoke.py"],
        "M10",
    ),
    (
        "protocol_goldens",
        stage_protocol_goldens,
        [
            ROOT / "src" / "traffic_twin" / "protocol" / "codec.py",
            ROOT / "src" / "traffic_twin" / "protocol" / "messages.py",
            ROOT / "scripts" / "generate_protocol_goldens.py",
        ],
        "M10",
    ),
]

PENDING_STAGES: list[tuple[str, str]] = [
    ("valley_network (M11)", "full-valley AOI extraction + SUMO net"),
    ("demand_and_sims (M12)", "synthetic OD, 24h runs, FCD Parquet"),
    ("terrain_imagery_buildings (M13)", "DEM/Sentinel/OSM bakers, category B"),
    ("unity_world (M14)", "editor bakers; needs Unity editor + licence"),
    ("unity_vehicle_layer (M15)", "instanced rendering + live client in editor"),
    ("replay_bake (M16)", ".ktdt baker after docs/protocol/REPLAY_FORMAT.md"),
    ("scenario_sweeps (M17)", "controllers x demand x seeds, category D"),
    ("ml_layer (M18)", "GNN/RL training, categories E"),
    ("cinematic_renders (M19)", "4K Recorder captures, category I"),
]


def run_stage(name: str, fn: Callable[[], None], inputs: list[Path], force: bool) -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    marker = CACHE_DIR / f"{name}.json"
    key = _hash_inputs(inputs)
    if not force and marker.is_file():
        try:
            cached = json.loads(marker.read_text(encoding="utf-8"))
            if cached.get("input_sha256") == key and cached.get("status") == "ok":
                return "cached"
        except (ValueError, OSError):
            pass
    fn()
    marker.write_text(
        json.dumps({"stage": name, "input_sha256": key, "status": "ok"}, indent=2) + "\n",
        encoding="utf-8",
    )
    return "ran"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-gb", type=float, default=56.0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", default=None, help="run only the named stage")
    args = parser.parse_args(argv)
    if not (50.0 <= args.target_gb <= 60.0):
        print(f"WARNING: --target-gb {args.target_gb} outside the 50-60 GB band; "
              "corpus target remains 56 GB (directive §2).")
    failures = 0
    for name, fn, inputs, milestone in STAGES:
        if args.only and name != args.only:
            continue
        try:
            status = run_stage(name, fn, inputs, args.force)
            print(f"[{status}] {name} ({milestone})")
        except Exception as exc:  # keep going: later milestones may still proceed
            failures += 1
            print(f"[FAIL] {name}: {exc}")
    if not args.only:
        for name, why in PENDING_STAGES:
            print(f"[PENDING] {name}: {why}")
    print(f"build_all done: {len(STAGES)} stages registered, failures={failures}, target={args.target_gb:.0f}GB")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
