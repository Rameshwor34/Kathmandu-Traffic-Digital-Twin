"""Build (--export) or verify the R2 tables of every finished tier. SUMO is not needed."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from analyse_robustness import read, text  # noqa: E402
from traffic_twin.robustness.analysis_r2 import analyse  # noqa: E402

OUT = ROOT / "research/results/robustness/r2"


def tables():
    nominal = {}
    for r in read(OUT.parent / "r1/summary.csv"):
        if r["rule"] == "global":
            nominal.setdefault((r["pattern"], int(r["level_veh_h"])), {})[r["family"]] = float(r["mean"])
    rows, draws = [], []
    for path in sorted(OUT.glob("runs_*.csv")):
        rows += read(path)
        draws += read(path.with_name(path.name.replace("runs", "draws")))
    return {f"{k}.csv": text(v) for k, v in analyse(rows, draws, nominal, 32).items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    export = parser.parse_args().export
    for name, content in tables().items():
        if export:
            (OUT / name).write_text(content, encoding="utf-8", newline="\n")
        elif (OUT / name).read_text(encoding="utf-8") != content:
            raise ValueError(f"published {name} differs from the rebuilt table")
        if name in ("leaders.csv", "information.csv"):
            print(content)


if __name__ == "__main__":
    main()
