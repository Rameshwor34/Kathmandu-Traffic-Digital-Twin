"""Resumable, idempotent, cache-keyed corpus build (directive v2 §6, M10 skeleton).

Usage:
  python -m ktdt.build_all [--only NAME] [--force] [--allow-synthetic]

Stages are registered below as they land per milestone. A stage is skipped
when its cache marker in .ktdt_cache/ matches the hash of its declared
inputs (and --force is not given); otherwise it runs and rewrites the
marker. Unity and research stages are explicit --only commands in ktdt.milestones.

M10 stages: storage_report, sumo_verify, protocol_goldens.
M11 stages: valley_network (five-municipality extraction + SUMO net).
M12 stages: demand_and_sims (synthetic OD, 24h runs, FCD Parquet).
M13 stages: terrain_imagery_buildings (DEM/Sentinel/OSM buildings, category B).
Later stages (M14 Unity world, ...) are
added to STAGES as their milestones land; each must be a documented,
re-runnable command (directive §5a).

--allow-synthetic: off by default. When set, synthetic fallbacks are written
to separate paths (e.g., *_synthetic.tif, *_synthetic.parquet) for explicit
fallback only. Real data sources are always attempted first.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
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
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(chunk)
        else:
            digest.update(b"<missing>")
    return digest.hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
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
    rc = module.main(["--check"])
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


VALLEY_EXTRACTION_DIR = ROOT / "data" / "derived" / "valley_network"
VALLEY_SUMONET_DIR = ROOT / "data" / "derived" / "valley_sumonet_v2"
VALLEY_NET_PATH = VALLEY_SUMONET_DIR / "valley_v2.net.xml"
M12_SIM_OUT_DIR = ROOT / "data" / "sim_out"
TERRAIN_IMAGERY_DIR = ROOT / "data" / "derived" / "s4_geodata"  # S4 rebake; M13R outputs (province boundary) superseded
TERRAIN_DEM_DIR = TERRAIN_IMAGERY_DIR / "dem"
TERRAIN_SENTINEL_DIR = TERRAIN_IMAGERY_DIR / "sentinel"
TERRAIN_BUILDINGS_DIR = TERRAIN_IMAGERY_DIR / "buildings"
TERRAIN_ALIGNMENT_DIR = TERRAIN_IMAGERY_DIR / "alignment"
VALLEY_BOUNDARY_PATH = ROOT / "configs" / "boundaries" / "kathmandu_valley_5mun.geojson"  # pinned in S3
VALLEY_POLICY_OSM_XML = VALLEY_EXTRACTION_DIR / "pilot.policy.osm.xml"
NEPA_LATEST_PBF = ROOT / "datasets" / "external" / "osm" / "kathmandu-metropolitan-pilot" / "nepal-latest.osm.pbf"


def stage_valley_network() -> None:
    """Extract the valley and build or verify the canonical S5 v2 network."""
    metadata_path = VALLEY_EXTRACTION_DIR / "metadata.json"
    if not metadata_path.is_file():
        command = [
            sys.executable,
            str(ROOT / "scripts" / "extract_osm_pilot.py"),
            "--aoi",
            "valley",
            "--output-dir",
            str(VALLEY_EXTRACTION_DIR),
        ]
        print(f"valley extraction: {' '.join(command)}")
        completed = subprocess.run(command, cwd=ROOT, check=False)
        if completed.returncode != 0 or not metadata_path.is_file():
            raise RuntimeError(
                f"valley extraction failed rc={completed.returncode}"
            )
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("aoi") != "valley" or metadata.get("scope_is_full_valley") is not True:
        raise RuntimeError(
            f"valley extraction metadata mismatch: aoi={metadata.get('aoi')!r} "
            f"scope_is_full_valley={metadata.get('scope_is_full_valley')!r}"
        )
    restrictions = VALLEY_SUMONET_DIR / "turn_restrictions.json"
    manifest = VALLEY_SUMONET_DIR / "build_manifest.json"
    if not VALLEY_NET_PATH.is_file():
        for script in ("extract_turn_restrictions.py", "build_valley_net_v2.py"):
            subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT, check=True)

    # Never overwrite an existing network with a mismatched or incomplete build.
    record = json.loads(manifest.read_text(encoding="utf-8"))
    turns = json.loads(restrictions.read_text(encoding="utf-8"))
    checks = {
        "source_osm_xml_sha256": VALLEY_POLICY_OSM_XML,
        "policy_sha256": ROOT / "configs" / "sumo" / "kathmandu_net.yaml",
        "restrictions_sha256": restrictions,
        "net_sha256": VALLEY_NET_PATH,
    }
    for key, path in checks.items():
        if record.get(key) != _sha256_file(path):
            raise RuntimeError(f"v2 manifest mismatch for {path}. Check inputs and rebuild v2.")
    if turns.get("osm_xml_sha256") != record["source_osm_xml_sha256"]:
        raise RuntimeError("v2 restrictions reference a different OSM extraction")
    if NEPA_LATEST_PBF.is_file() and turns.get("pbf_sha256") != _sha256_file(NEPA_LATEST_PBF):
        raise RuntimeError("v2 restrictions reference a different PBF")
    print(f"verified valley network: {VALLEY_NET_PATH}")


def _complete_day(path: Path, net_sha: str) -> bool:
    import pyarrow.parquet as pq

    from traffic_twin.sumo.demand_m12 import DEFAULT_INTERVAL_COUNTS

    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["valley_net_sha256"] != net_sha or manifest["seed"] != 42:
            return False
        for offset, (interval, count) in enumerate(DEFAULT_INTERVAL_COUNTS.items()):
            label = interval.replace(":", "").replace("-", "to")
            entry = manifest["scenarios"][label]
            if entry["status"] != "COMPLETED" or entry["n_vehicles"] != count:
                return False
            if entry["seed"] != manifest["seed"] + offset:
                return False
            rows = {"tripinfo": entry["tripinfo_metrics"]["vehicle_count"], "fcd": entry["fcd_rows"]}
            for kind, count_rows in rows.items():
                expected = Path(label) / f"{kind}.parquet"
                if Path(entry[f"{kind}_parquet"]) != expected:
                    return False
                if pq.read_metadata(path.parent / expected).num_rows != count_rows:
                    return False
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def stage_demand_and_sims() -> Path:
    """Run the full synthetic M12 day against the verified v2 network."""
    previous = set(M12_SIM_OUT_DIR.glob("m12_valley_*/m12_manifest.json"))
    # Run M12 scenarios
    command = [
        sys.executable,
        str(ROOT / "scripts" / "run_m12_scenarios.py"),
        "--valley-net",
        str(VALLEY_NET_PATH),
        "--output-dir",
        str(M12_SIM_OUT_DIR),
    ]
    print(f"M12 demand and sims: {' '.join(command)}")
    completed = subprocess.run(command, cwd=ROOT, check=False, timeout=10800)
    if completed.returncode != 0:
        raise RuntimeError(f"M12 scenarios failed rc={completed.returncode}")

    created = set(M12_SIM_OUT_DIR.glob("m12_valley_*/m12_manifest.json")) - previous
    net_sha = _sha256_file(VALLEY_NET_PATH)
    for path in created:
        if _complete_day(path, net_sha):
            return path
    raise RuntimeError("M12 did not produce a complete day of tripinfo and FCD Parquet")


def stage_terrain_imagery_buildings() -> None:
    """M13: DEM (GLO-30), Sentinel-2 imagery, OSM buildings for valley AOI (category B).

    Re-runnable commands (directive §5a):
      .venv python scripts/bake_dem_real.py \
          --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
          --output-dir data/derived/s4_geodata/dem
      .venv python scripts/bake_sentinel_real.py \
          --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
          --output-dir data/derived/s4_geodata/sentinel
      .venv python scripts/bake_buildings_real.py \
          --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
          --pbf datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf \
          --output-dir data/derived/s4_geodata/buildings

    Outputs:
      - DEM: COG, EPSG:32645, 30 m, float32 NaN nodata, GLO-30 DSM heights (EGM2008)
      - Sentinel: COG, EPSG:32645, 10 m, B02/B03/B04/B08 float32 reflectance + SCL
      - Buildings: GeoParquet (EPSG:32645) with height_source and extraction accounting
      - Alignment: overlay PNG + measured vector/raster offset (alignment.json)

    --allow-synthetic flag (off by default) writes synthetic output to
    separate paths for explicit fallback only.
    """
    TERRAIN_IMAGERY_DIR.mkdir(parents=True, exist_ok=True)

    # Get allow_synthetic from command line (stored in global)
    allow_synthetic = getattr(stage_terrain_imagery_buildings, 'allow_synthetic', False)

    # 1. DEM (GLO-30 Copernicus DEM 30m)
    dem_manifest = TERRAIN_DEM_DIR / "dem_manifest.json"
    if not dem_manifest.is_file():
        command = [
            sys.executable,
            str(ROOT / "scripts" / "bake_dem_real.py"),
            "--boundary",
            str(VALLEY_BOUNDARY_PATH),
            "--output-dir",
            str(TERRAIN_DEM_DIR),
        ]
        if allow_synthetic:
            command.append("--allow-synthetic")
        print(f"DEM bake: {' '.join(command)}")
        completed = subprocess.run(command, cwd=ROOT, check=False, timeout=3600)
        if completed.returncode != 0 or not dem_manifest.is_file():
            raise RuntimeError(f"DEM bake failed rc={completed.returncode}")

    # 2. Sentinel-2 imagery
    sentinel_manifest = TERRAIN_SENTINEL_DIR / "sentinel_manifest.json"
    if not sentinel_manifest.is_file():
        command = [
            sys.executable,
            str(ROOT / "scripts" / "bake_sentinel_real.py"),
            "--boundary",
            str(VALLEY_BOUNDARY_PATH),
            "--output-dir",
            str(TERRAIN_SENTINEL_DIR),
        ]
        if allow_synthetic:
            command.append("--allow-synthetic")
        print(f"Sentinel bake: {' '.join(command)}")
        completed = subprocess.run(command, cwd=ROOT, check=False, timeout=3600)
        if completed.returncode != 0 or not sentinel_manifest.is_file():
            raise RuntimeError(f"Sentinel bake failed rc={completed.returncode}")

    # 3. OSM buildings (from Geofabrik Nepal PBF)
    buildings_manifest = TERRAIN_BUILDINGS_DIR / "buildings_manifest.json"
    if not buildings_manifest.is_file():
        command = [
            sys.executable,
            str(ROOT / "scripts" / "bake_buildings_real.py"),
            "--boundary",
            str(VALLEY_BOUNDARY_PATH),
            "--pbf",
            str(NEPA_LATEST_PBF),
            "--output-dir",
            str(TERRAIN_BUILDINGS_DIR),
        ]
        if allow_synthetic:
            command.append("--allow-synthetic")
        print(f"Buildings bake: {' '.join(command)}")
        completed = subprocess.run(command, cwd=ROOT, check=False, timeout=3600)
        if completed.returncode != 0 or not buildings_manifest.is_file():
            raise RuntimeError(f"Buildings bake failed rc={completed.returncode}")

    # 4. Overlay + measured co-registration (S4)
    alignment_report = TERRAIN_ALIGNMENT_DIR / "alignment.json"
    command = [
        sys.executable,
        str(ROOT / "scripts" / "create_alignment_overlay.py"),
        "--boundary", str(VALLEY_BOUNDARY_PATH),
        "--dem", str(TERRAIN_DEM_DIR / "dem_utm.tif"),
        "--sentinel", str(TERRAIN_SENTINEL_DIR / "sentinel_utm.tif"),
        "--scl", str(TERRAIN_SENTINEL_DIR / "sentinel_scl_utm.tif"),
        "--buildings", str(TERRAIN_BUILDINGS_DIR / "buildings.parquet"),
        "--output-dir", str(TERRAIN_ALIGNMENT_DIR),
    ]
    print(f"Alignment overlay: {' '.join(command)}")
    completed = subprocess.run(command, cwd=ROOT, check=False, timeout=1800)
    if completed.returncode != 0 or not alignment_report.is_file():
        raise RuntimeError(f"Alignment overlay failed rc={completed.returncode}")

    print(f"Terrain/imagery/buildings ready: {TERRAIN_IMAGERY_DIR}")


STAGES: list[tuple[str, Callable[[], Path | None], list[Path], str]] = [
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
    (
        "valley_network",
        stage_valley_network,
        [
            ROOT / "scripts" / "extract_osm_pilot.py",
            ROOT / "scripts" / "extract_turn_restrictions.py",
            ROOT / "scripts" / "build_valley_net_v2.py",
            ROOT / "datasets" / "external" / "boundaries" / "bagmati.geojson",
            ROOT / "configs" / "network" / "network.yaml",
        ],
        "M11",
    ),
    (
        "demand_and_sims",
        stage_demand_and_sims,
        [
            ROOT / "scripts" / "run_m12_scenarios.py",
            ROOT / "src" / "traffic_twin" / "sumo" / "demand_m12.py",
            ROOT / "src" / "traffic_twin" / "sumo" / "demand.py",
            ROOT / "src" / "traffic_twin" / "sumo" / "demand_scenarios.py",
            ROOT / "src" / "traffic_twin" / "sumo" / "net_audit.py",
            ROOT / "src" / "ktdt" / "sim_out_to_parquet.py",
            VALLEY_NET_PATH,
        ],
        "M12",
    ),
    (
        "terrain_imagery_buildings",
        stage_terrain_imagery_buildings,
        [
            ROOT / "scripts" / "bake_dem_real.py",
            ROOT / "scripts" / "bake_sentinel_real.py",
            ROOT / "scripts" / "bake_buildings_real.py",
            ROOT / "scripts" / "create_alignment_overlay.py",
            ROOT / "src" / "traffic_twin" / "buildings.py",
            ROOT / "src" / "traffic_twin" / "rasters.py",
            ROOT / "src" / "traffic_twin" / "sentinel.py",
            ROOT / "src" / "traffic_twin" / "alignment.py",
            VALLEY_BOUNDARY_PATH,
            NEPA_LATEST_PBF,
        ],
        "S4",
    ),
    # Inventory the outputs produced by all preceding stages.
    (
        "storage_report",
        stage_storage_report,
        [ROOT / "scripts" / "storage_report.py", ROOT / "data" / "provenance.json"],
        "M10",
    ),
]


def run_stage(name: str, fn: Callable[[], Path | None], inputs: list[Path], force: bool) -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    marker = CACHE_DIR / f"{name}.json"
    if name == "demand_and_sims":
        stage_valley_network()
    key = _hash_inputs(inputs)
    if name not in {"valley_network", "storage_report"} and not force and marker.is_file():
        try:
            cached = json.loads(marker.read_text(encoding="utf-8"))
            if cached.get("input_sha256") == key and cached.get("status") == "ok":
                if name != "demand_and_sims":
                    return "cached"
                net_sha = _sha256_file(VALLEY_NET_PATH)
                if _complete_day(Path(cached.get("manifest", "")), net_sha):
                    return "cached"
        except (ValueError, OSError, TypeError):
            pass
    manifest = fn()
    record = {"stage": name, "input_sha256": key, "status": "ok"}
    if manifest is not None:
        record["manifest"] = str(manifest)
    marker.write_text(
        json.dumps(record, indent=2) + "\n",
        encoding="utf-8",
    )
    return "ran"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", default=None, help="run only the named stage")
    parser.add_argument("--allow-synthetic", action="store_true", help="allow synthetic fallbacks for geodata stages")
    args = parser.parse_args(argv)
    from ktdt.milestones import STEPS
    if args.only in STEPS:
        if args.only == "scenario_sweeps":
            STEPS[args.only](force=args.force)
        else:
            STEPS[args.only]()
        return 0
    if args.only and args.only not in {s[0] for s in STAGES}:
        parser.error(f"unknown stage: {args.only}")

    # Pass allow_synthetic to the terrain stage
    stage_terrain_imagery_buildings.allow_synthetic = args.allow_synthetic
    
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
        print("Additional stages via --only: " + ", ".join(STEPS))
    print(f"build_all done: failures={failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())