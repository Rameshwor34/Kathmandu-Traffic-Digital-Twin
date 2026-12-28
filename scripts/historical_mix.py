"""JICA Fig. 4.3 sensitivity. Reuse frozen R1 routes, controller settings and seeds."""

import argparse
import hashlib
import json
import statistics
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from analyse_robustness import read, text

from traffic_twin.robustness import batch, settings
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX

OUT = batch.ROOT / "research/results/robustness/historical_mix"
R1 = OUT.parent / "r1"
CACHE = batch.CACHE / "historical_mix"
# JICA 2019 transport survey, Appendix 4, Figure 4.3, pp. A4-16 to A4-17.
SHARES = (69, 68, 74, 72, 70, 68, 68, 69, 71)
TARGET = statistics.median(SHARES) / 100
BASE = DEFAULT_MIX["motorcycle"]


def promote(source, target, demand):
    """Independent deterministic thinning of the non-motorcycle classes only."""
    tree = ET.parse(source)
    vehicles = tree.findall("vehicle")
    before = sum(v.attrib["type"] == "motorcycle" for v in vehicles)
    changes = 0
    for v in vehicles:
        key = f"mix-v1|{demand}|{v.attrib['id']}".encode()
        u = int.from_bytes(hashlib.sha256(key).digest()[:8], "big") / 2**64
        if v.attrib["type"] != "motorcycle" and u < (TARGET - BASE) / (1 - BASE):
            v.set("type", "motorcycle")
            changes += 1
    # duarouter inserts definitions just before the first vehicle of that class.
    # An earlier promotion must not reference a type SUMO has yet to load.
    root = tree.getroot()
    moto = root.find("./vType[@id='motorcycle']")
    if moto is None:
        raise ValueError("route has no motorcycle type")
    first = root.find("./vehicle[@type='motorcycle']")
    if first is not None and list(root).index(first) < list(root).index(moto):
        root.remove(moto)
        root.insert(0, moto)
    target.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target, encoding="utf-8", xml_declaration=True)
    return len(vehicles), before, before + changes


def means(rows):
    return {
        f: statistics.mean(float(r["mean_delay_s"]) for r in rows if r["family"] == f)
        for f in settings.FAMILIES
    }


def paired(rows):
    """Ten matched seeds, positive difference when max-pressure has less delay."""
    arms = ("actuated", "max_pressure")
    pairs = {(int(r["seed"]), r["family"]): r for r in rows if r["family"] in arms}
    gaps, clean = [], []
    for seed in range(511, 521):
        a, b = [pairs[seed, arm] for arm in arms]
        diff = float(a["mean_delay_s"]) - float(b["mean_delay_s"])
        gaps.append(diff)
        if not int(a["teleports"]) and not int(b["teleports"]):
            clean.append(diff)
    return {
        "actuated_minus_pressure_s": round(statistics.mean(gaps), 5),
        "pressure_wins": sum(d > 0 for d in gaps),
        "loo_min_s": round((sum(gaps) - max(gaps)) / 9, 5),
        "loo_max_s": round((sum(gaps) - min(gaps)) / 9, 5),
        "no_teleport_pairs": len(clean),
        "no_teleport_difference_s": round(statistics.mean(clean), 5) if clean else None,
        "unfinished_or_uninserted": sum(
            int(r["unfinished"]) + int(r["never_inserted"]) for r in pairs.values()
        ),
    }


def run(workers):
    study = batch.load_study("r1")
    selected = json.loads((R1 / "selection.json").read_text())
    if selected["runner_sha256"] != batch.runner_sha():
        raise ValueError("runner mismatch")
    cells = [
        (p, l, s)
        for p in study.patterns
        for l in (1500, 2000, 2500)
        for s in range(511, 521)
    ]
    ids = {batch.demand_id(*cell) for cell in cells}
    old = [
        r
        for r in read(R1 / "confirmation.csv")
        if r["demand"] in ids and "global" in r["rules"].split("+")
    ]
    batch.check_pairing(old)
    base = {(r["demand"], r["family"]): r for r in old}
    if len(base) != len(old) or len(old) != len(cells) * len(settings.FAMILIES):
        raise ValueError("incomplete baseline")
    sources = batch.prepare(study, cells, workers)
    shares = batch.design_shares(study)
    jobs, counts = [], []
    code = batch.harness_sha(), batch.runner_sha()
    for cell in cells:
        name = batch.demand_id(*cell)
        path = CACHE / "routes" / name / "routes.rou.xml"
        n, b, a = promote(sources[name]["path"], path, name)
        route = {"path": path, "sha256": batch.sha(path)}
        counts.append(
            {
                "demand": name,
                "vehicles": n,
                "original_moto": b,
                "stress_moto": a,
                "original_sha256": sources[name]["sha256"],
                "stress_sha256": route["sha256"],
            }
        )
        for f in settings.FAMILIES:
            setting = settings.make(f, selected["families"][f]["global"]["values"])
            ref = base[name, f]
            if (
                ref["setting"] != setting.id
                or ref["routes_sha256"] != sources[name]["sha256"]
            ):
                raise ValueError(f"baseline mismatch for {name} {f}")
            job = batch.make_job(study, setting, cell, route, shares, code)
            job["folder"] = str(CACHE / "runs" / setting.id / name)
            jobs.append(job)
    print(f"{len(jobs)} jobs, all baseline hashes checked", flush=True)
    rows, errors = batch.run_batch(jobs, workers)
    if errors or None in rows:
        raise ValueError(str(errors[:3]))
    batch.check_pairing(rows)
    for r in rows:
        if int(r["cohort"]) != int(base[r["demand"], r["family"]]["cohort"]):
            raise ValueError("cohort changed")
    cases, checks = [], []
    for p in study.patterns:
        for level in (1500, 2000, 2500):

            def subset(data, pattern=p, volume=level):
                return [
                    r
                    for r in data
                    if r["pattern"] == pattern and int(r["level_veh_h"]) == volume
                ]

            original, stress = means(subset(old)), means(subset(rows))
            for label, data in (("baseline", old), ("stress", rows)):
                checks.append(
                    {
                        "pattern": p,
                        "level_veh_h": level,
                        "mix": label,
                        **paired(subset(data)),
                    }
                )
            for f in settings.FAMILIES:
                cases.append(
                    {
                        "pattern": p,
                        "level_veh_h": level,
                        "family": f,
                        "original_mean_s": round(original[f], 5),
                        "stress_mean_s": round(stress[f], 5),
                        "original_best": int(original[f] == min(original.values())),
                        "stress_best": int(stress[f] == min(stress.values())),
                    }
                )
    OUT.mkdir(exist_ok=True)
    for name, values in (
        ("routes", counts),
        ("runs", rows),
        ("cases", cases),
        ("diagnostics", checks),
    ):
        (OUT / f"{name}.csv").write_text(text(values), encoding="utf-8", newline="\n")
    print("Complete", len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    run(parser.parse_args().workers)
