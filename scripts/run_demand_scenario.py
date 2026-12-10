"""M6 seeded synthetic demand scenario run on converted SUMO nets.

Usage:
  python scripts/run_demand_scenario.py [--net PATH] [--output-dir DIR]
      [--vehicles N] [--seed INT] [--end SECONDS] [--timeout SECONDS]
      [--full-pilot] [--full-pilot-vehicles N] [--full-pilot-timeout SECONDS]

Generates a SYNTHETIC, uncalibrated scenario (seeded random connected walks,
assumed vehicle mix - see traffic_twin.sumo.demand_scenarios), runs the real
SUMO binary headless, ingests tripinfo, audits the converted net's effective
lane/speed policy, and writes demand_manifest.json (git-ignored output dir).
No result here is observed Kathmandu traffic.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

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
    from traffic_twin.sumo.demand_scenarios import (
        DemandScenarioError,
        audit_converted_net,
        generate_scenario,
    )
    from traffic_twin.sumo.runner import ingest_tripinfo
    from traffic_twin.sumo.simulation_config import SimulationConfig
    from traffic_twin.sumo.smoke import SmokeError, find_sumo_executable, run_sumo_timed

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--net", default="data/generated/sumo/sample_m4/sample.lefthand.net.xml")
    parser.add_argument("--output-dir", default="data/generated/sumo/demand_m6")
    parser.add_argument("--vehicles", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--end", type=float, default=600.0)
    parser.add_argument("--timeout", type=float, default=300.0)
    parser.add_argument("--full-pilot", action="store_true")
    parser.add_argument("--full-pilot-net", default="data/generated/sumo/kmc_pilot_m4/kmc_pilot.net.xml")
    parser.add_argument("--full-pilot-vehicles", type=int, default=300)
    parser.add_argument("--full-pilot-timeout", type=float, default=1200.0)
    parser.add_argument("--full-pilot-end", type=float, default=600.0)
    args = parser.parse_args(argv)

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else ROOT / path

    try:
        executable = find_sumo_executable()
    except SmokeError as exc:
        print(f"sumo not found: {exc}", file=sys.stderr)
        return 2

    output_dir = resolve(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    def run_one(
        label: str,
        net_path: Path,
        *,
        n_vehicles: int,
        end_s: float,
        timeout_s: float,
        scenario_id: str,
    ) -> tuple[dict, bool]:
        run_dir = output_dir / label
        run_dir.mkdir(parents=True, exist_ok=True)
        audit = audit_converted_net(net_path)
        scenario = generate_scenario(
            net_path,
            n_vehicles=n_vehicles,
            seed=args.seed,
            begin=0.0,
            end=end_s,
            scenario_id=scenario_id,
        )
        routes_path = run_dir / "demand.rou.xml"
        write_routes(scenario, routes_path, overwrite=True)
        config = SimulationConfig(
            network_path=str(net_path),
            routes_path=str(routes_path),
            begin=0.0,
            end=end_s,
            step_length=1.0,
            seed=args.seed,
            scenario_id=scenario_id,
            outputs={"tripinfo-output": "tripinfo.xml"},
            provenance={
                "demand": "SYNTHETIC seeded scenario (M6), not observed traffic",
                "mix_shares_assumed_not_measured": True,
            },
        )
        config_path = run_dir / "demand.sumocfg"
        config.write_config(config_path, overwrite=True)
        timed = run_sumo_timed(
            [str(executable), "-c", str(config_path)], cwd=run_dir, timeout_s=timeout_s
        )
        ran_ok = timed["returncode"] == 0 and not timed["timed_out"]
        metrics = None
        ingest_note = None
        if ran_ok:
            try:
                metrics = ingest_tripinfo(run_dir / "tripinfo.xml")
            except Exception as exc:
                ingest_note = f"tripinfo ingest: {exc}"
        entry = {
            "label": "SYNTHETIC SEEDED DEMAND (M6) - not observed Kathmandu traffic",
            "net_path": str(net_path),
            "net_sha256": _sha256(net_path),
            "net_bytes": net_path.stat().st_size,
            "scenario_id": scenario_id,
            "seed": args.seed,
            "n_vehicles_generated": n_vehicles,
            "sim_end_s": end_s,
            "config_fingerprint": config.fingerprint(),
            "scenario_counts": scenario.counts(),
            "scenario_dict": scenario.as_dict(),
            "net_policy_audit": audit,
            "osm_coverage_measured_m2u2": {
                "lanes_fraction": 0.0782,
                "maxspeed_fraction": 0.0246,
                "source": "docs/CHECKPOINT.md M2-U2 real-graph audit; remainder took netconvert typemap defaults",
            },
            "status": "COMPLETED" if ran_ok else ("TIMED_OUT" if timed["timed_out"] else "FAILED"),
            "returncode": timed["returncode"],
            "wall_seconds": timed["wall_seconds"],
            "peak_working_set_bytes": timed["peak_working_set_bytes"],
            "memory_method": "peak polled Windows working set (psapi GetProcessMemoryInfo, 50 ms poll); None = unavailable on this platform",
            "tripinfo_metrics": metrics,
            "ingest_note": ingest_note,
            "stderr_tail": timed["stderr_tail"],
        }
        return entry, ran_ok

    net_path = resolve(args.net)
    if not net_path.is_file():
        print(f"net file not found: {net_path}", file=sys.stderr)
        return 2
    try:
        sample_entry, ok = run_one(
            "sample", net_path,
            n_vehicles=args.vehicles, end_s=args.end, timeout_s=args.timeout,
            scenario_id="m6_sample_demand",
        )
    except DemandScenarioError as exc:
        print(f"demand generation failed: {exc}", file=sys.stderr)
        return 1

    manifest: dict = {
        "sumo_executable": str(executable),
        "sumo_version": _sumo_version(executable),
        "sample": sample_entry,
    }
    all_ok = ok

    if args.full_pilot:
        pilot_net = resolve(args.full_pilot_net)
        if not pilot_net.is_file():
            print(f"full pilot net not found: {pilot_net}", file=sys.stderr)
            return 2
        try:
            pilot_entry, pilot_ok = run_one(
                "full_pilot", pilot_net,
                n_vehicles=args.full_pilot_vehicles, end_s=args.full_pilot_end,
                timeout_s=args.full_pilot_timeout,
                scenario_id="m6_full_pilot_demand",
            )
        except DemandScenarioError as exc:
            print(f"full-pilot demand generation failed: {exc}", file=sys.stderr)
            return 1
        manifest["full_pilot"] = pilot_entry
        all_ok = all_ok and pilot_ok

    manifest_path = output_dir / "demand_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    for label in ("sample", "full_pilot"):
        if label in manifest:
            entry = manifest[label]
            metrics = entry["tripinfo_metrics"]
            completed_txt = (
                f"completed={metrics['vehicle_count']}/{entry['n_vehicles_generated']}"
                if metrics else "completed=0 (no tripinfo)"
            )
            print(f"{label}: status={entry['status']} wall={entry['wall_seconds']}s "
                  f"peak_working_set_bytes={entry['peak_working_set_bytes']} {completed_txt}")
            print(f"{label} counts: {entry['scenario_counts']}")
    print(f"manifest: {manifest_path}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
