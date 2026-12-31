"""Verify triplet pairing and reproduce the post hoc two-sign study without SUMO."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import io
import itertools
import json
import math
import xml.etree.ElementTree as ET
from statistics import fmean, median

from review_timing import FILE, OUT, PATTERNS, ROOT, TIERS, read, require

SAMPLE = (0, 1, 16, 17)
KEYS = tuple(itertools.product(TIERS, PATTERNS, (1500, 2000, 2500), SAMPLE, (0, 1)))
METRICS = ("cohort", "finished", "unfinished", "never_inserted", "mean_delay_s",
           "p95_delay_s", "teleports", "collisions", "signal_violations", "short_all_red")
SUMMARY = OUT / "signed_summary.csv"


def key(r):
    return r["tier"], r["pattern"], int(r["level_veh_h"]), int(r["draw"]), int(r["replicate"])


def index(records):
    rows = {}
    for r in records:
        k = key(r)
        require(k not in rows, "duplicate run")
        rows[k] = r
    return rows


def validate(r):
    n, done, moving, waiting = (int(r[f]) for f in METRICS[:4])
    require(n > 0 and done+moving+waiting == n and min(done, moving, waiting) >= 0,
            "invalid scheduled counts")
    require(all(math.isfinite(float(r[f])) and float(r[f]) >= 0 for f in METRICS[4:]),
            "invalid run metric")
    require(len(bytes.fromhex(r["routes_sha256"])) == 32, "invalid route digest")


def load():
    zero = index(r for tier in TIERS for r in read(ROOT / "r2" / f"runs_{tier}.csv")
                 if r["arm"] == "webster_informed" and int(r["draw"]) in SAMPLE)
    original = index(r for tier in TIERS for r in read(OUT / f"runs_{tier}_32.csv")
                     if abs(int(r["volume_error_pct"])) == 30 and int(r["draw"]) in SAMPLE)
    added = index(read(OUT / "signed_runs.csv"))
    replay = index(read(OUT / "signed_replay.csv"))
    require(all(set(t) == set(KEYS) for t in (original, zero, added)), "schedule coverage")
    require(set(replay) == {k for k in KEYS if k[0] == "medium" and k[3] == 0}, "pilot coverage")
    require(all(r == original[k] for k, r in replay.items()), "pilot mismatch")
    plans = {(r["tier"], r["pattern"], int(r["level_veh_h"]), int(r["draw"])): r
             for r in read(FILE)}
    panel = []
    for k in KEYS:
        ref, old, new = zero[k], original[k], added[k]
        signed = 30 if (k[-1] + k[-2]) % 2 else -30
        require(int(old["volume_error_pct"]) == signed and int(new["volume_error_pct"]) == -signed
                and all(x["miss_pct"] == "0" and x["arm"] == "webster_forecast" for x in (old, new)),
                "sign assignment")
        plan = plans[k[:-1]]
        pair = {zero[k[:-1]+(rep,)]["seed"]: zero[k[:-1]+(rep,)]["routes_sha256"]
                for rep in (0, 1)}
        require(len(pair) == 2 and hashlib.sha256(json.dumps(pair, sort_keys=True).encode()).hexdigest()
                == plan["pair_sha256"], "timing design")
        runs = {0: ref, signed: old, -signed: new}
        for x in runs.values():
            validate(x)
            require(all(x[field] == ref[field] for field in ("routes_sha256", "cohort", "seed")),
                    "route mismatch")
        for a, b in itertools.combinations(runs, 2):
            if plan[f"W{a}"] == plan[f"W{b}"]:
                require(all(runs[a][m] == runs[b][m] for m in METRICS), "negative control")
        panel.append((k, runs, plan))
    return panel


def delta(x, y):
    return round(float(x["mean_delay_s"])-float(y["mean_delay_s"]), 3)


def estimate(group, first, second):
    """Exact box bounds for a paired mean. Shared actions cancel at every cap."""
    values, down, up = [], [], []
    for _, arms, plan in group:
        x, y = arms[first], arms[second]
        different = plan[f"W{first}"] != plan[f"W{second}"]
        values.append(delta(x, y))
        down.append(1-int(y["finished"])/int(y["cohort"]) if different else 0)
        up.append(1-int(x["finished"])/int(x["cohort"]) if different else 0)
    mean = fmean(values)
    result = dict(pairs=len(values), first=first, second=second,
                  mean_s=round(mean, 6), median_s=round(median(values), 6),
                  first_lower=sum(v < 0 for v in values),
                  first_higher=sum(v > 0 for v in values), equal=values.count(0),
                  same_program=sum(p[f"W{first}"] == p[f"W{second}"] for _, _, p in group))
    for cap in (300, 1200):
        result[f"lo_{cap}"] = round(mean - cap*fmean(down), 6)
        result[f"hi_{cap}"] = round(mean + cap*fmean(up), 6)
    return result


def reports(panel):
    subsets = {"pooled": panel}
    for index, groups in enumerate((TIERS, PATTERNS, (1500, 2000, 2500))):
        for value in groups:
            subsets[str(value)] = [row for row in panel if row[0][index] == value]
    for block in (0, 1):
        subsets[f"block_{block+1}"] = [r for r in panel if r[0][3]//16 == block]
    return [dict(group=name, **estimate(rows, a, b)) for name, rows in subsets.items()
            for a, b in [(-30, 30), (-30, 0), (30, 0)]]


def digest(panel):
    def change(x):
        return "better" if x < 0 else "worse" if x > 0 else "tie"

    combinations = Counter((change(delta(r[-30], r[0])), change(delta(r[30], r[0])))
                           for _, r, _ in panel)
    totals = {e: {m: sum(int(r[e][m]) for _, r, _ in panel)
                  for m in (*METRICS[:4], *METRICS[6:])} for e in (-30, 0, 30)}
    return combinations, totals


def verify_raw():
    """Optional local audit of every pilot replay and new run against SUMO output."""
    cache = ROOT.parents[2] / ".ktdt_cache/robustness"
    count = 0
    for folder, name in (("pilot", "signed_replay.csv"), ("new", "signed_runs.csv")):
        for r in read(OUT / name):
            tier, p, n, d, _ = key(r)
            seed = r["seed"]
            route = cache / "r2" / tier / f"{p}_{n:05d}" / f"d{d:02d}" / f"seed_{seed}.rou.xml"
            require(hashlib.sha256(route.read_bytes()).hexdigest() == r["routes_sha256"], "raw routes")
            wait = {t.get("id"): 3600-float(t.get("depart")) for t in ET.parse(route).iter("vehicle")
                    if 600 <= float(t.get("depart")) < 2400}
            seen, finished = set(), 0
            src = cache / "signed_volume" / folder / tier / seed / "tripinfo.xml.gz"
            with gzip.open(src) as f:
                for trip in ET.parse(f).iter("tripinfo"):
                    vid = trip.get("id")
                    if vid not in wait:
                        continue
                    require(vid not in seen, "duplicate raw trip")
                    seen.add(vid)
                    finished += float(trip.get("arrival")) >= 0
                    wait[vid] = float(trip.get("timeLoss")) + float(trip.get("departDelay"))
            require(tuple(int(r[m]) for m in METRICS[:4]) ==
                    (len(wait), finished, len(seen)-finished, len(wait)-len(seen)), "raw counts")
            require(round(fmean(wait.values()), 3) == float(r["mean_delay_s"]), "raw delay")
            count += 1
    print("Verified", count, "local trip files.")


def verify(write=False):
    panel = load()
    results = reports(panel)
    stream = io.StringIO()
    writer = csv.DictWriter(stream, results[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(results)
    if write:
        SUMMARY.write_text(stream.getvalue(), encoding="utf8", newline="\n")
    require(SUMMARY.read_text(encoding="utf8") == stream.getvalue(), "signed summary changed")
    return panel, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    panel, table = verify(args.write)
    if args.raw:
        verify_raw()
    print("Verified 18 original replays, 216 triplets and 36 paired comparisons.")
    for row in table[:3]:
        print(row)
    print(*digest(panel), sep="\n")
