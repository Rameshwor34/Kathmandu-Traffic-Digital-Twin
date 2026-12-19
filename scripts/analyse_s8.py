"""Generate paired S8 tables from verified tuning and evaluation batches."""
import csv
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from traffic_twin.study import ROOT, SWEEP, frozen_plan, results, sha  # noqa: E402
from traffic_twin.study_stats import analyse  # noqa: E402

OUT = ROOT / "research/results/s8"


def main():
    expected = frozen_plan()
    if yaml.safe_load(SWEEP.read_text(encoding="utf-8")) != expected:
        raise ValueError("evaluation differs from frozen selection")
    rows, manifest = results(SWEEP)
    for key in ("subnet_sha256", "harness_code_sha256", "sumo_version"):
        if manifest[key] != expected["tuning"][key]:
            raise ValueError(f"{key} differs between tuning and evaluation")
    tables = analyse(rows)
    OUT.mkdir(exist_ok=True, parents=True)
    report = {key: manifest[key] for key in (
        "label", "config", "subnet_sha256", "sumo_version", "harness_code_sha256",
        "runs_completed", "runs_csv_sha256")}
    report["analysis"] = {p.name: sha(p) for p in (
        Path(__file__), ROOT / "src/traffic_twin/study.py", ROOT / "src/traffic_twin/study_stats.py")}
    report["tables"] = {}
    for name, table in tables.items():
        path = OUT / f"{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(table)
        report["tables"][path.name] = sha(path)
        print(path.name, len(table))
    (OUT / "manifest.json").write_text(json.dumps(report, indent=2) + "\n",
                                        encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
