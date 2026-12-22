"""Compare every finished R3 condition with the R1 baseline on the same seeds (no SUMO)."""
import argparse
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from analyse_robustness import read, text  # noqa: E402
from run_r3 import valid  # noqa: E402
from traffic_twin.study_stats import tau_b  # noqa: E402

OUT = ROOT / "research/results/robustness/r3"
ARMS = ("fixed_time", "coordinated", "webster", "actuated", "max_pressure")
SEEDS = range(511, 521)
CHECKED = ("step05", "widths", "filtering")  # conditions with a preregistered validity check


def collect(rows):
    data = defaultdict(dict)
    for r in rows:
        data[r["pattern"], int(r["level_veh_h"]), r["family"]][int(r["seed"])] = float(r["mean_delay_s"])
    return data


def compare(base, changed, condition):
    """Arms missing from ``changed`` keep their baseline runs."""
    picks = np.random.default_rng(703).integers(len(SEEDS), size=(10000, len(SEEDS)))
    cases, arms = [], []
    for p, level in sorted({k[:2] for k in changed}):
        old = {a: np.array([base[p, level, a][s] for s in SEEDS]) for a in ARMS}
        new = {a: np.array([changed.get((p, level, a), base[p, level, a])[s] for s in SEEDS]) for a in ARMS}
        gap = {k: v["actuated"] - v["max_pressure"] for k, v in (("old", old), ("new", new))}
        low, high = np.percentile(gap["new"][picks].mean(axis=1), [2.5, 97.5])
        lead = [min(ARMS, key=lambda a: v[a].mean()) for v in (old, new)]
        flipped = bool(gap["old"].mean() * gap["new"].mean() < 0 and (low > 0 or high < 0))
        cases.append(dict(condition=condition, pattern=p, level_veh_h=level, baseline_leader=lead[0],
                          leader=lead[1], leader_changed=int(lead[0] != lead[1]),
                          tau_b=tau_b([v.mean() for v in old.values()], [v.mean() for v in new.values()]),
                          baseline_gap_s=round(gap["old"].mean(), 3), gap_s=round(gap["new"].mean(), 3),
                          gap_low_s=round(low, 3), gap_high_s=round(high, 3), gap_flipped=int(flipped)))
        for a in ARMS:
            arms.append(dict(condition=condition, pattern=p, level_veh_h=level, arm=a,
                             baseline_s=round(old[a].mean(), 3), delay_s=round(new[a].mean(), 3),
                             change_s=round((new[a] - old[a]).mean(), 3)))
    return cases, arms


def verdict(cases):
    return bool(sum(c["leader_changed"] for c in cases) >= 3
                or any(c["gap_flipped"] and c["level_veh_h"] == 2500 for c in cases))


def safe(rows):
    """R3j and R3k bar: no collision and no signal violation in any run."""
    return not any(int(r[k]) for r in rows for k in ("collisions", "signal_violations"))


def without_collisions(base, rows):
    """Post hoc: leaders by case after dropping, for every arm, each seed with a collision in that case."""
    bad = {(r["pattern"], int(r["level_veh_h"]), int(r["seed"])) for r in rows if int(r["collisions"])}
    new, out = collect(rows), []
    for case in sorted({k[:2] for k in new}):
        seeds = [s for s in SEEDS if (*case, s) not in bad]
        lead = [min(ARMS, key=lambda a: np.mean([d[(*case, a)][s] for s in seeds])) for d in (base, new)]
        out.append(dict(pattern=case[0], level_veh_h=case[1], seeds_kept=len(seeds), baseline_leader=lead[0],
                        leader=lead[1], leader_changed=int(lead[0] != lead[1])))
    return out


def summarise(name, cases, passed):
    return dict(condition=name, cases=len(cases), leaders_changed=sum(x["leader_changed"] for x in cases),
                gaps_flipped=sum(x["gap_flipped"] for x in cases),
                mean_tau_b=round(float(np.mean([x["tau_b"] for x in cases])), 4),
                validity={None: "not set", True: "pass", False: "fail"}[passed],
                changes_the_picture="not applied" if passed is False else "yes" if verdict(cases) else "no")


def tables():
    base = collect(r for r in read(OUT.parent / "r1/confirmation.csv") if "global" in r["rules"].split("+"))
    cases, arms, summary = [], [], []
    for name in ("startup", "sublane", "detect10", "detect20", "step05", "widths", "filtering",
                 "detect40", "actuated10", "actuated20", "actuated40", "capacity", "retuned", "apart", "wide", "imagery"):
        path = OUT / f"runs_{name}.csv"
        if path.is_file():
            rows = read(path)
            # Lane sharing is judged against the lane-based runs on the same lane-width copy.
            against = collect(read(OUT / "runs_widths.csv")) if name == "filtering" else base
            passed = valid(rows) if name in CHECKED else safe(rows) if name in ("capacity", "retuned", "apart", "wide", "imagery") else None
            c, a = compare(against, collect(rows), name)
            cases, arms = cases + c, arms + a
            summary.append(summarise(name, c, passed))
    for rate in (10, 20, 40):  # both controllers miss the same vehicles
        paths = [OUT / f"runs_{kind}{rate}.csv" for kind in ("detect", "actuated")]
        if all(p.is_file() for p in paths):
            c, a = compare(base, collect(r for p in paths for r in read(p)), f"both{rate}")
            cases, arms = cases + c, arms + a
            summary.append(summarise(f"both{rate}", c, None))
    extra = {}
    if (OUT / "runs_retuned.csv").is_file():
        extra["retuned_without_collisions.csv"] = text(without_collisions(base, read(OUT / "runs_retuned.csv")))
    return {**extra, "cases.csv": text(cases), "arms.csv": text(arms), "summary.csv": text(summary)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    export = parser.parse_args().export
    for name, content in tables().items():
        if export:
            (OUT / name).write_text(content, encoding="utf-8", newline="\n")
        elif (OUT / name).read_text(encoding="utf-8") != content:
            raise ValueError(f"published {name} differs from the rebuilt table")
        print(content)


if __name__ == "__main__":
    main()
