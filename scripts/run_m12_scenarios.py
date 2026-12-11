"""M12 24h synthetic demand simulations on valley net with FCD output.

Usage:
  python scripts/run_m12_scenarios.py [--valley-net PATH] [--output-dir DIR]
      [--seed INT] [--intervals INTERVAL...] [--timeout SECONDS]
      [--max-parallel N] [--only-tripinfo] [--only-fcd]

Runs SYNTHETIC TOD scenarios (seeded, assumed mix, random walks) on the
M11 valley SUMO net. Generates tripinfo and/or FCD outputs, converts to
zstd Parquet via ktdt.sim_out_to_parquet. All outputs explicitly synthetic.

Outputs under data/sim_out/m12_valley_<timestamp>/:
  <tod_label>/
    demand.rou.xml
    demand.sumocfg
    tripinfo.xml (if --only-tripinfo or default)
    fcd.xml (if --only-fcd or default)
    tripinfo.parquet (zstd)
    fcd.parquet (zstd)
    scenario_manifest.json
  m12_manifest.json (aggregated)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sumo_version(executable: Path) -> str:
    completed = subprocess.run(
        [str(executable), "--version"], capture_output=True, text=True, timeout=60,
        check=False,
    )
    first = (completed.stdout or completed.stderr).strip().splitlines()
    return first[0] if first else "unknown"


def main(argv: list[str] | None = None) -> int:
    from traffic_twin.sumo.demand import write_routes
    from traffic_twin.sumo.demand_m12 import generate_24h_scenario_set
    from traffic_twin.sumo.runner import ingest_tripinfo
    from traffic_twin.sumo.simulation_config import SimulationConfig
    from traffic_twin.sumo.smoke import SmokeError, find_sumo_executable, run_sumo_timed
    from ktdt.sim_out_to_parquet import convert as tripinfo_to_parquet

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--valley-net",
        default="data/derived/valley_sumonet/valley.net.xml",
    )
    parser.add_argument("--output-dir", default="data/sim_out")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--intervals",
        nargs="+",
        default=[
            "00:00-06:00", "06:00-07:00", "07:00-08:00", "08:00-09:00",
            "09:00-11:00", "11:00-13:00", "13:00-15:00", "15:00-16:00",
            "16:00-17:00", "17:00-18:00", "18:00-19:00", "19:00-22:00",
            "22:00-24:00",
        ],
    )
    parser.add_argument("--timeout", type=float, default=1800.0)
    parser.add_argument("--max-parallel", type=int, default=1)
    parser.add_argument("--only-tripinfo", action="store_true")
    parser.add_argument("--only-fcd", action="store_true")
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    try:
        executable = find_sumo_executable()
    except SmokeError as exc:
        print(f"sumo not found: {exc}", file=sys.stderr)
        return 2

    valley_net = resolve(args.valley_net)
    if not valley_net.is_file():
        print(f"valley net not found: {valley_net}", file=sys.stderr)
        return 2

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_base = resolve(args.output_dir) / f"m12_valley_{timestamp}"
    output_base.mkdir(parents=True, exist_ok=True)

    print(f"valley net: {valley_net} ({valley_net.stat().st_size} bytes, sha256={_sha256(valley_net)[:16]}...)")
    print(f"output dir: {output_base}")
    print(f"intervals: {args.intervals}")
    print(f"seed: {args.seed}")

    # Generate all 24h scenarios
    all_scenarios = generate_24h_scenario_set(valley_net, base_seed=args.seed)
    scenario_map = {s.scenario_id: s for s in all_scenarios}

    # Filter to requested intervals
    requested_ids = [f"m12_valley_{i.replace(':', '').replace('-', 'to')}" for i in args.intervals]
    scenarios = [scenario_map[sid] for sid in requested_ids if sid in scenario_map]
    if not scenarios:
        print("no matching scenarios for requested intervals", file=sys.stderr)
        return 1

    run_tripinfo = not args.only_fcd
    run_fcd = not args.only_tripinfo

    manifest: dict[str, Any] = {
        "generator": "scripts/run_m12_scenarios.py",
        "valley_net": str(valley_net),
        "valley_net_sha256": _sha256(valley_net),
        "valley_net_bytes": valley_net.stat().st_size,
        "sumo_executable": str(executable),
        "sumo_version": _sumo_version(executable),
        "seed": args.seed,
        "intervals_requested": args.intervals,
        "scenarios_generated": len(scenarios),
        "run_tripinfo": run_tripinfo,
        "run_fcd": run_fcd,
        "provenance": {
            "demand": "SYNTHETIC TOD (M12) - seeded random walks, assumed mix, NOT observed Kathmandu traffic",
            "mix_shares_assumed_not_measured": True,
            "od_matrix": "synthetic zone fractions (DEFAULT_OD_FRACTIONS), not calibrated",
        },
        "scenarios": {},
    }

    all_ok = True

    for scenario in scenarios:
        label = scenario.scenario_id.replace("m12_valley_", "")
        run_dir = output_base / label
        run_dir.mkdir(parents=True, exist_ok=True)

        print(f"\n=== {scenario.scenario_id} ({label}) ===")
        print(f"  vehicles: {len(scenario.routes)}, window: {scenario.begin:.0f}-{scenario.end:.0f}s")

        # Write routes
        routes_path = run_dir / "demand.rou.xml"
        write_routes(scenario, routes_path, overwrite=True)

        # Build outputs dict
        outputs = {}
        if run_tripinfo:
            outputs["tripinfo-output"] = "tripinfo.xml"
        if run_fcd:
            outputs["fcd-output"] = "fcd.xml"

        config = SimulationConfig(
            network_path=valley_net,
            routes_path=routes_path,
            begin=scenario.begin,
            end=scenario.end,
            step_length=1.0,
            seed=args.seed,
            scenario_id=scenario.scenario_id,
            outputs=outputs,
            provenance={
                "demand": "SYNTHETIC TOD (M12) - not observed traffic",
                "tod_label": scenario.provenance.get("tod_label", "unknown"),
            },
        )
        config_path = run_dir / "demand.sumocfg"
        config.write_config(config_path, overwrite=True)

        # Run SUMO
        timed = run_sumo_timed(
            [str(executable), "-c", str(config_path)],
            cwd=run_dir,
            timeout_s=args.timeout,
        )
        ran_ok = timed["returncode"] == 0 and not timed["timed_out"]

        tripinfo_metrics = None
        fcd_rows = None
        tripinfo_parquet = None
        fcd_parquet = None

        if ran_ok:
            # Tripinfo -> Parquet
            if run_tripinfo:
                tripinfo_path = run_dir / "tripinfo.xml"
                if tripinfo_path.is_file():
                    try:
                        tripinfo_metrics = ingest_tripinfo(tripinfo_path)
                        # Convert to Parquet
                        parquet_path = run_dir / "tripinfo.parquet"
                        n_rows = tripinfo_to_parquet(tripinfo_path, parquet_path)
                        tripinfo_parquet = str(parquet_path.relative_to(output_base))
                        print(f"  tripinfo: {n_rows} vehicles -> {parquet_path.name}")
                    except Exception as exc:
                        print(f"  tripinfo conversion failed: {exc}")

        # FCD -> Parquet
        if run_fcd:
            fcd_path = run_dir / "fcd.xml"
            if fcd_path.is_file():
                try:
                    # Convert FCD XML to Parquet
                    parquet_path = run_dir / "fcd.parquet"
                    from ktdt.sim_out_to_parquet import convert_fcd
                    n_rows = convert_fcd(fcd_path, parquet_path)
                    fcd_parquet = str(parquet_path.relative_to(output_base))
                    fcd_rows = n_rows
                    print(f"  fcd: {n_rows} vehicle-steps -> {parquet_path.name}")
                except Exception as exc:
                    print(f"  fcd conversion failed: {exc}")

        entry = {
            "scenario_id": scenario.scenario_id,
            "tod_label": label,
            "begin_s": scenario.begin,
            "end_s": scenario.end,
            "n_vehicles": len(scenario.routes),
            "seed": scenario.seed,
            "config_fingerprint": config.fingerprint(),
            "status": "COMPLETED" if ran_ok else ("TIMED_OUT" if timed["timed_out"] else "FAILED"),
            "returncode": timed["returncode"],
            "wall_seconds": timed["wall_seconds"],
            "peak_working_set_bytes": timed["peak_working_set_bytes"],
            "tripinfo_metrics": tripinfo_metrics,
            "tripinfo_parquet": tripinfo_parquet,
            "fcd_rows": fcd_rows,
            "fcd_parquet": fcd_parquet,
            "stderr_tail": timed["stderr_tail"],
        }
        manifest["scenarios"][label] = entry
        all_ok = all_ok and ran_ok

        if ran_ok:
            print(f"  status=COMPLETED wall={timed['wall_seconds']:.1f}s peak_mem={timed['peak_working_set_bytes']}")
            if tripinfo_metrics:
                print(f"  tripinfo: completed={tripinfo_metrics['vehicle_count']} mean_tt={tripinfo_metrics['mean_travel_time']:.1f}s")
            if fcd_rows:
                print(f"  fcd: rows={fcd_rows}")
        else:
            print(f"  status={entry['status']} wall={timed['wall_seconds']:.1f}s rc={timed['returncode']}")

    # Write aggregated manifest
    manifest_path = output_base / "m12_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\nmanifest: {manifest_path}")

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())