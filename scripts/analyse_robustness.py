"""Build or verify the R1 tables from the published run tables. SUMO is not needed.

Without --export the tables are rebuilt and compared with the published files.
"""
import argparse
import csv
import io
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traffic_twin.robustness import settings as st  # noqa: E402
from traffic_twin.robustness.analysis_r1 import confirm, curves, reversals  # noqa: E402

OUT = ROOT / "research/results/robustness/r1"


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def text(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def tables():
    config = yaml.safe_load((ROOT / "configs/robustness/r1.yaml").read_text(encoding="utf-8"))
    development = read(OUT / "development.csv")
    initial = {f: {s.id for s in st.expand(f, config["grids"][f])} for f in st.FAMILIES}
    found = {"curves": curves(development), "reversals": reversals(development, initial)}
    if (OUT / "confirmation.csv").is_file():
        found.update(confirm(read(OUT / "confirmation.csv"),
                             read(ROOT / "research/results/s8/comparisons.csv"),
                             config["confirmation"]["seeds"]))
    return {f"{name}.csv": text(rows) for name, rows in found.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="write the tables")
    args = parser.parse_args()
    built = tables()
    for name, content in built.items():
        if args.export:
            (OUT / name).write_text(content, encoding="utf-8", newline="\n")
        elif (OUT / name).read_text(encoding="utf-8") != content:
            raise ValueError(f"published {name} differs from the rebuilt table")
    print(json.dumps({name: content.count("\n") - 1 for name, content in built.items()}))
    if "primary.csv" in built:
        print(built["primary.csv"])


if __name__ == "__main__":
    main()
