"""Audit fresh demand by scheduled elapsed time and accrued delay, without new runs."""
import argparse
import csv
import gzip
import hashlib
import io
import math
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/robustness/clearance/prospective"
DATA = ROOT / "research/results/robustness/prospective/runs.csv"
OUT = ROOT / "research/paper/review"
ARMS = ("F", "C", "A", "P30", "W")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def render(rows):
    s = io.StringIO()
    writer = csv.DictWriter(s, rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return s.getvalue()


def cs(v):
    x = float(v)*100
    check(abs(x-round(x)) < 1e-6, "precision beyond centiseconds")
    return round(x)


def tripinfo(stream, scheduled, stop):
    # Costs in centiseconds. Uninserted vehicles accrue elapsed waiting time.
    values = {key: (stop-t, stop-t, 0) for key, t in scheduled.items()}
    for trip in ET.parse(stream).iter("tripinfo"):
        key = trip.get("id")
        if key not in values:
            continue
        check(values[key][2] == 0, "duplicate trip")
        depart = cs(trip.get("depart"))
        arrival = cs(trip.get("arrival"))
        late = cs(trip.get("departDelay"))
        check(abs(depart-scheduled[key]-late) <= 1, "departure mismatch")
        end = stop if arrival < 0 else arrival
        check(depart <= end <= stop and end-depart == cs(trip.get("duration")), "duration mismatch")
        values[key] = (late+cs(trip.get("timeLoss")), end-scheduled[key], 1 if arrival < 0 else 2)
    return np.array(list(values.values()), dtype=np.int64)


def summarize(meta, x, early):
    out = []
    for cutoff, group in ((2400, x), (2160, x[early])):
        finished = group[:, 2] == 2
        row = dict(meta, cutoff=cutoff, cohort=len(group), finished=int(finished.sum()),
                   unfinished=int((group[:, 2] == 1).sum()), outside=int((group[:, 2] == 0).sum()))
        for i, name in enumerate(("delay", "elapsed")):
            row[name+"_cs"] = int(group[:, i].sum())
            row["finished_"+name+"_cs"] = int(group[finished, i].sum())
            row[name+"_p95_cs"] = int(np.sort(group[:, i])[math.ceil(.95*len(group))-1])
        out.append(row)
    return out


def schedule(rows):
    seed = rows[0]["seed"]
    path = CACHE / "routes" / f"{seed}.rou.xml"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    check(all(r["routes_sha256"] == digest for r in rows), "route hash")
    scheduled = {v.get("id"): cs(v.get("depart")) for v in ET.parse(path).iter("vehicle")
                 if 600 <= float(v.get("depart")) < 2400}
    early = np.array([t < 216000 for t in scheduled.values()])
    totals, paired, matched = [], [], {}
    for r in rows:
        arm = r["arm"]
        for prefix, horizon in (("", 3600), ("end_", 7200)):
            stop = int(r[prefix+"stop_s"])
            if horizon == 3600 or r["phase"] != "complete":
                with gzip.open(CACHE / seed / arm / f"{horizon}.xml.gz") as f:
                    x = tripinfo(f, scheduled, 100*stop)
            if horizon == 3600:
                initial = x
            else:
                done = initial[:, 2] == 2
                check(np.array_equal(initial[done], x[done]), "completed trip changed")
                check((x[:, 1] >= initial[:, 1]).all(), "elapsed decreased")
            totals += summarize(dict(seed=seed, horizon=horizon, arm=arm), x, early)
            if arm in ("A", "P30"):
                matched[arm, horizon] = x
    for horizon in (3600, 7200):
        for i, name in enumerate(("delay", "elapsed")):
            change = matched["A", horizon][:, i] - matched["P30", horizon][:, i]
            paired.append(dict(seed=seed, horizon=horizon, metric=name,
                               a_lower=int((change < 0).sum()), p_lower=int((change > 0).sum()),
                               equal=int((change == 0).sum())))
    return totals, paired


def extract():
    runs = sorted(read(DATA), key=lambda r: (r["seed"], ARMS.index(r["arm"])))
    tasks = [list(rows) for _, rows in groupby(runs, key=lambda r: r["seed"])]
    totals, pairs = [], []
    with ProcessPoolExecutor(3) as pool:
        for t, p in pool.map(schedule, tasks):
            totals.extend(t)
            pairs.extend(p)
    return {"horizon_runs.csv": totals, "horizon_pairs.csv": pairs}


def table(runs, pairs):
    source = {(int(r["seed"]), r["arm"]): r for r in read(DATA)}
    check(len(source) == 720 and len(runs) == 2880 and len(pairs) == 576, "coverage")
    indexed, matched = {}, {}
    for row in runs:
        key = (int(row["horizon"]), int(row["cutoff"]), int(row["seed"]), row["arm"])
        horizon, cutoff, seed, arm = key
        check(key not in indexed, "duplicate row")
        item = {k: int(v) for k, v in row.items() if k != "arm"}
        indexed[key] = item
        ref = source[seed, arm]
        check(seed == 180001+16*int(ref["case"])+2*int(ref["draw"])+int(ref["replicate"]), "seed")
        check(min(item.values()) >= 0 and item["finished"] > 0, "negative or empty outcome")
        check(item["finished"]+item["unfinished"]+item["outside"] == item["cohort"], "cohort")
        for metric in ("delay", "elapsed"):
            total = item[metric+"_cs"]
            done = item["finished_"+metric+"_cs"]
            check(done <= total and (done == total or item["cohort"] > item["finished"]), "completed costs")
        if cutoff == 2400:
            prefix = "" if horizon == 3600 else "end_"
            for name, field in [("cohort","cohort"), ("finished","finished"),
                                ("unfinished","unfinished"), ("outside","never_inserted")]:
                check(item[name] == int(ref[prefix+field]), "XML count mismatch")
            check(abs(item["delay_cs"]/(100*item["cohort"])-float(ref[prefix+"mean_delay_s"]))
                  <= 0.00050001, "XML delay mismatch")
    for row in pairs:
        key = (int(row["horizon"]), int(row["seed"]), row["metric"])
        check(key not in matched, "duplicate comparison")
        counts = tuple(int(row[k]) for k in ("a_lower", "p_lower", "equal"))
        check(min(counts) >= 0 and sum(counts) == int(source[key[1], "A"]["cohort"]), "matched counts")
        matched[key] = counts
    for (h, cutoff, seed, arm), v in indexed.items():
        if cutoff == 2160:
            full = indexed[h, 2400, seed, arm]
            for name in ("cohort", "unfinished", "finished", "outside", "delay_cs", "elapsed_cs"):
                check(v[name] <= full[name], "inconsistent subset")
        if h == 7200:
            original = indexed[3600, cutoff, seed, arm]
            check(v["cohort"] == original["cohort"] and v["finished"] >= original["finished"]
                  and v["elapsed_cs"] >= original["elapsed_cs"], "inconsistent follow-up")
    scores, conflicts = [], []
    for h in (3600, 7200):
        for b, span in enumerate((range(8), range(4), range(4,8))):
            seeds = [180001+16*k+2*d+r for k in range(9) for d in span for r in range(2)]
            for metric in ("delay","elapsed"):
                tag = dict(horizon=h, block=b, metric=metric)
                for group in ("all", "early", "completed"):
                    cutoff = 2160 if group == "early" else 2400
                    num = ("finished_" if group == "completed" else "")+metric+"_cs"
                    den = "finished" if group == "completed" else "cohort"
                    rows = [[indexed[h, cutoff, s, a] for a in ARMS] for s in seeds]
                    check(all(len({r["cohort"] for r in x}) == 1 for x in rows), "common cohort")
                    values = np.array([[r[num]/r[den]/100 for r in x] for x in rows])
                    panel = values.reshape(9, len(span), 2, 5).mean(axis=2)
                    regret = (panel-panel.min(axis=2, keepdims=True)).mean(axis=1).max(axis=0)
                    for i, a in enumerate(ARMS):
                        totals = {name: sum(r[i][name] for r in rows)
                                  for name in ("cohort","finished","unfinished","outside")}
                        scores.append(dict(**tag, group=group, arm=a, **totals,
                                           used=totals[den], mean_s=round(values[:,i].mean(),6),
                                           unfinished_pct=round(100*totals["unfinished"]/totals["cohort"], 6),
                                           outside_pct=round(100*totals["outside"]/totals["cohort"], 6),
                                           regret_s=round(regret[i],6)))
                    if group != "all":
                        continue
                    for i, j, arm in ((2,3,"A"),(3,2,"P30")):
                        n = lo = tail = both = complete = clean = lower = higher = same = 0
                        for s, row in zip(seeds, rows):
                            a, p, tie = matched[h, s, metric]
                            u, v = (a,p) if arm == "A" else (p,a)
                            lower += u
                            higher += v
                            same += tie
                            if row[i][num] >= row[j][num]:
                                continue
                            n += 1
                            minority = u < v
                            worse = row[i][metric+"_p95_cs"] > row[j][metric+"_p95_cs"]
                            lo += minority
                            tail += worse
                            both += minority and worse
                            if minority and worse and all(row[m]["finished"] == row[m]["cohort"]
                                                          for m in (i, j)):
                                complete += 1
                                field = "all_teleports" if h == 3600 else "end_all_teleports"
                                clean += all(int(source[s, ARMS[m]][field]) == 0 for m in (i, j))
                        conflicts.append(dict(**tag, arm=arm, schedules=len(seeds), mean_lower=n,
                                              lower_mean_fewer_wins=lo, lower_mean_higher_p95=tail,
                                              lower_mean_both=both, both_complete=complete,
                                              both_complete_zero_teleports=clean, records_lower=lower,
                                              records_higher=higher, records_tied=same))
    return {"horizon_scores.csv": scores, "horizon_conflicts.csv": conflicts}


def verify(xml=False, write=False):
    raw = extract() if xml else {f: read(OUT/f) for f in ("horizon_runs.csv", "horizon_pairs.csv")}
    results = table(raw["horizon_runs.csv"], raw["horizon_pairs.csv"])
    if xml:
        results.update(raw)
    for name, rows in results.items():
        data = render(rows)
        if write:
            (OUT/name).write_text(data, encoding="utf8", newline="\n")
        check((OUT/name).read_text(encoding="utf8") == data, name)
    print("Verified both horizons, 720 runs, three cohorts and matched vehicle contrasts.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", action="store_true", help="read local compressed simulator outputs")
    parser.add_argument("--write", action="store_true", help="replace derived tables")
    verify(**vars(parser.parse_args()))
