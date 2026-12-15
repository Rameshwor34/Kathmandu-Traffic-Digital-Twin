"""Resumable, idempotent, cache-keyed corpus build (directive v2 §6, M10 skeleton).

Usage:
  python -m ktdt.build_all --target-gb 56 [--force] [--allow-synthetic]

Stages are registered below as they land per milestone. A stage is skipped
when its cache marker in .ktdt_cache/ matches the hash of its declared
inputs (and --force is not given); otherwise it runs and rewrites the
marker. Stages that are not implemented yet are reported as PENDING and
never counted as done.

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
            digest.update(path.read_bytes())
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


VALLEY_EXTRACTION_DIR = ROOT / "data" / "derived" / "valley_network"
VALLEY_SUMONET_DIR = ROOT / "data" / "derived" / "valley_sumonet"
VALLEY_NET_PATH = VALLEY_SUMONET_DIR / "valley.net.xml"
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
    """M11: five-municipality valley extraction + left-hand SUMO net.

    Re-runnable command (directive §5a):
      .venv python scripts/extract_osm_pilot.py --aoi valley \
          --output-dir data/derived/valley_network
    followed by netconvert (traffic_twin.sumo.netconvert.run_netconvert,
    --proj.utm --lefthand) on pilot.policy.osm.xml. Existing outputs are
    verified, never overwritten (extractor refuses existing output dirs).
    """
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
    if not VALLEY_NET_PATH.is_file():
        from traffic_twin.sumo.netconvert import (
            find_netconvert,
            parse_net_summary,
            run_netconvert,
        )

        executable = find_netconvert()
        if executable is None:
            raise RuntimeError("netconvert not found (install eclipse-sumo into .venv)")
        policy_xml = VALLEY_EXTRACTION_DIR / "pilot.policy.osm.xml"
        run = run_netconvert(policy_xml, VALLEY_NET_PATH, lefthand=True, timeout_s=3600)
        summary = parse_net_summary(VALLEY_NET_PATH)
        manifest = {
            "netconvert": str(executable),
            "source_osm_xml": str(policy_xml),
            "command": run["command"],
            "lefthand": True,
            "net_xml": str(VALLEY_NET_PATH),
            "size_bytes": VALLEY_NET_PATH.stat().st_size,
            "extraction_metadata": str(metadata_path),
            **summary,
        }
        VALLEY_SUMONET_DIR.mkdir(parents=True, exist_ok=True)
        (VALLEY_SUMONET_DIR / "valley_conversion_manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
        )
        print(
            f"valley net: junctions={summary['junctions']} edges={summary['edges']} "
            f"connections={summary['connections']} tl_logics={summary['tl_logics']} "
            f"lefthand={summary['lefthand']} net_offset={summary['net_offset_xy']}"
        )
    print(f"valley network ready: {VALLEY_EXTRACTION_DIR}, {VALLEY_NET_PATH}")


def stage_demand_and_sims() -> None:
    """M12: synthetic OD/demand, 24h runs on valley net, FCD + tripinfo -> Parquet.

    Re-runnable command (directive §5a):
      .venv python scripts/run_m12_scenarios.py \
          --valley-net data/derived/valley_sumonet/valley.net.xml \
          --output-dir data/sim_out

    Runs TOD scenarios (morning/evening peaks, off-peak) with seeded
    synthetic demand, generates tripinfo.xml and fcd.xml, converts both
    to zstd Parquet via ktdt.sim_out_to_parquet. All outputs synthetic.
    """
    # Check if any M12 output already exists (cache by valley net + script)
    manifest_glob = list(M12_SIM_OUT_DIR.glob("m12_valley_*/m12_manifest.json"))
    if manifest_glob:
        # Verify the latest manifest matches current valley net + script
        latest = max(manifest_glob, key=lambda p: p.stat().st_mtime)
        manifest = json.loads(latest.read_text(encoding="utf-8"))
        valley_net_sha = manifest.get("valley_net_sha256", "")
        if valley_net_sha and valley_net_sha == _sha256_file(VALLEY_NET_PATH):
            print(f"M12 outputs exist and match valley net: {latest.parent}")
            return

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

    # Verify at least one scenario produced Parquet
    parquet_count = sum(1 for _ in M12_SIM_OUT_DIR.rglob("*.parquet"))
    if parquet_count == 0:
        raise RuntimeError("M12 ran but produced no Parquet outputs")
    print(f"M12 demand and sims done: {parquet_count} Parquet files under {M12_SIM_OUT_DIR}")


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
    (
        "valley_network",
        stage_valley_network,
        [
            ROOT / "scripts" / "extract_osm_pilot.py",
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
]

PENDING_STAGES: list[tuple[str, str]] = [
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
    parser.add_argument("--allow-synthetic", action="store_true", help="allow synthetic fallbacks for geodata stages")
    args = parser.parse_args(argv)
    if not (50.0 <= args.target_gb <= 60.0):
        print(f"WARNING: --target-gb {args.target_gb} outside the 50-60 GB band; "
              "corpus target remains 56 GB (directive §2).")
    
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
        for name, why in PENDING_STAGES:
            print(f"[PENDING] {name}: {why}")
    print(f"build_all done: {len(STAGES)} stages registered, failures={failures}, target={args.target_gb:.0f}GB")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())