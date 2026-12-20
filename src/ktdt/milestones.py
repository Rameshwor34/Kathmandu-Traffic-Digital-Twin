"""Opt-in M14–M19 stages. Run with python -m ktdt.build_all --only NAME."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "unity/KTDT"
CACHE = ROOT / ".ktdt_cache"
CLIP = ROOT / "viewer/data/corridor.json.gz"


def script(name, *args):
    subprocess.run([sys.executable, ROOT / "scripts" / name, *args], cwd=ROOT, check=True)


def unity(method, *, quit_editor=True):
    editor = os.environ.get("UNITY_EDITOR", "C:/Program Files/Unity/Hub/Editor/2022.3.62f3/Editor/Unity.exe")
    CACHE.mkdir(exist_ok=True)
    log = CACHE / f"{method}.log"
    cmd = [editor, "-batchmode", "-projectPath", PROJECT, "-logFile", log, "-executeMethod",
           f"Ktdt.Editor.{method}"]
    if quit_editor:
        cmd.append("-quit")
    print("Unity log", log, flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True, timeout=1800)


def world():
    script("bake_world.py")
    unity("WorldBake.Build")
    unity("WorldCheck.Verify")


def vehicles():
    unity("TrafficBake.Install")


def replay():
    from ktdt.bake_replay import bake
    for controller in ("fixed_time", "coordinated", "actuated", "webster", "max_pressure"):
        bake(CLIP, None, PROJECT / "Assets/StreamingAssets" / (controller+".ktdt"), controller)
    unity("ReplayBake.Install")


def sweeps(force=False):
    from traffic_twin.study import SWEEP, results
    from traffic_twin.study_stats import analyse
    output = ROOT / "data/sim_out/s8_sweep"
    if force or not all((output / name).is_file() for name in ("runs.csv", "manifest.json")):
        script("run_experiments.py", "--config", SWEEP.relative_to(ROOT),
               "--max-parallel", "4", *(["--force"] if force else []))
    rows, manifest = results(SWEEP)
    reference = json.loads((ROOT/"research/results/s8/manifest.json").read_text())
    for field in ("subnet_sha256", "sumo_version", "runs_csv_sha256", "runs_completed"):
        if manifest[field] != reference[field]:
            raise ValueError(f"M17 differs from published S8 on {field}")
    for name, table in analyse(rows).items():
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=list(table[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
        if hashlib.sha256(stream.getvalue().encode()).hexdigest() != reference["tables"][name+".csv"]:
            raise ValueError(f"changed S8 table: {name}")
    print(f"Verified {len(rows)} matched runs and all S8 analysis tables")


def ml_layer():
    script("train_m18.py")


STEPS = {"unity_world": world, "unity_vehicle_layer": vehicles, "replay_bake": replay,
         "scenario_sweeps": sweeps, "ml_layer": ml_layer}
