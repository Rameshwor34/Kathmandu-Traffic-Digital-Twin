"""Matched vehicle-type analysis of the final prospective A and P30 panel.

Default checks are offline. --xml checks the retained SUMO cache as well.
--write requires --xml and intentionally replaces the two review tables.
"""
import argparse
import csv
import gzip
import hashlib
import io
import statistics
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "research/paper/review"
RUNS = ROOT / "research/results/robustness/prospective/runs.csv"
CACHE = ROOT / ".ktdt_cache/robustness/clearance/prospective"
TYPES = ("motorcycle", "passenger_car", "tempo", "bus", "truck")
ARMS = ("A", "P30")
FIELDS = ("vehicles", "A_unfinished", "A_outside", "P30_unfinished", "P30_outside",
          "A_cost_cs", "P30_cost_cs", "A_lower", "P30_lower", "ties",
          "A_lower_closed", "P30_lower_closed", "A_saved_cs", "P30_saved_cs")


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def render(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def panel(rows):
    pairs = {}
    for r in rows:
        if r["arm"] not in ARMS:
            continue
        k, d, j, seed = (int(r[x]) for x in ("case", "draw", "replicate", "seed"))
        check(0 <= k < 9 and 0 <= d < 8 and j in (0, 1)
              and seed == 180001 + 16*k + 2*d + j, "schedule")
        pair = pairs.setdefault(seed, {})
        check(r["arm"] not in pair, "duplicate arm")
        pair[r["arm"]] = r
    check(len(pairs) == 144, "coverage")
    for pair in pairs.values():
        check(set(pair) == set(ARMS), "missing arm")
        for field in ("routes_sha256", "cohort", "pattern", "level", "case", "draw", "replicate"):
            check(pair["A"][field] == pair["P30"][field], "pair " + field)
    return pairs


def cs(value):
    number = float(value)*100
    check(abs(number-round(number)) < 1e-6, "unexpected precision")
    return round(number)


def records(row, cohort):
    horizon = 3600 if row["phase"] == "complete" else 7200
    folder = CACHE / row["seed"] / row["arm"]
    records = {}
    with gzip.open(folder / f"{horizon}.xml.gz") as stream:
        for t in ET.parse(stream).iter("tripinfo"):
            key = t.attrib["id"]
            if key not in cohort:
                continue
            check(key not in records, "duplicate trip")
            check(t.attrib["vType"] == cohort[key][0], "vehicle type mismatch")
            cost = cs(t.attrib["timeLoss"]) + cs(t.attrib["departDelay"])
            records[key] = cost, "closed" if float(t.attrib["arrival"]) >= 0 else "unfinished"
    for key, (_, depart) in cohort.items():
        if key not in records:
            records[key] = cs(row["end_stop_s"])-depart, "outside"
    return records


def aggregate(cohort, outcomes):
    groups = {v: dict.fromkeys(FIELDS, 0) for v in TYPES}
    for key, (kind, _) in cohort.items():
        row = groups[kind]
        row["vehicles"] += 1
        for arm in ARMS:
            cost, state = outcomes[arm][key]
            check(cost >= 0 and state in ("closed", "outside", "unfinished"), "bad trip")
            row[arm+"_cost_cs"] += cost
            if state != "closed":
                row[arm+"_"+state] += 1
        difference = outcomes["P30"][key][0] - outcomes["A"][key][0]
        if difference:
            leader = "A" if difference > 0 else "P30"
            row[leader+"_lower"] += 1
            row[leader+"_saved_cs"] += abs(difference)
            row[leader+"_lower_closed"] += int(outcomes[leader][key][1] == "closed")
        else:
            row["ties"] += 1
    return groups


def extract(pair):
    r = pair["A"]
    path = CACHE / "routes" / (r["seed"] + ".rou.xml")
    check(hashlib.sha256(path.read_bytes()).hexdigest() == r["routes_sha256"], "route hash")
    cohort = {}
    for v in ET.parse(path).iter("vehicle"):
        depart = cs(v.attrib["depart"])
        if 60000 <= depart < 240000:
            check(v.attrib["id"] not in cohort and v.attrib["type"] in TYPES, "schedule type or ID")
            cohort[v.attrib["id"]] = v.attrib["type"], depart
    outcomes = {arm: records(pair[arm], cohort) for arm in ARMS}
    return [dict(seed=r["seed"], vehicle_type=k, **row)
            for k, row in aggregate(cohort, outcomes).items()]


def validate(pairs, rows):
    data = {}
    for r in rows:
        seed, kind = int(r["seed"]), r["vehicle_type"]
        check(seed in pairs and kind in TYPES and (seed, kind) not in data, "class key")
        x = {f: int(r[f]) for f in FIELDS}
        data[seed, kind] = x
        n = x["vehicles"]
        check(min(x.values()) >= 0 and n > 0, "class coverage")
        check(x["A_lower"] + x["P30_lower"] + x["ties"] == n, "matched counts")
        check(x["P30_cost_cs"] - x["A_cost_cs"] == x["A_saved_cs"] - x["P30_saved_cs"],
              "cost balance")
        for a, b in (ARMS, ARMS[::-1]):
            pending = x[a+"_unfinished"] + x[a+"_outside"]
            lower, closed = x[a+"_lower"], x[a+"_lower_closed"]
            check(0 <= lower - closed <= pending and closed <= n - pending, "open records")
            check(lower <= x[a+"_saved_cs"] <= x[b+"_cost_cs"]
                  and bool(lower) == bool(x[a+"_saved_cs"]), "matched savings")
    check(len(data) == len(pairs)*len(TYPES), "incomplete class table")
    for seed, pair in pairs.items():
        group = [data[seed, k] for k in TYPES]
        n = sum(x["vehicles"] for x in group)
        for a, r in pair.items():
            check(n == int(r["cohort"]) == int(r["end_cohort"]), "cohort mismatch")
            for field, source in (("unfinished", "end_unfinished"), ("outside", "end_never_inserted")):
                check(sum(x[a+"_"+field] for x in group) == int(r[source]), source)
            mean = sum(x[a+"_cost_cs"] for x in group)/(100*n)
            check(abs(mean-float(r["end_mean_delay_s"])) <= 0.000500001, "run mean")
    return data


def summary(pairs, data):
    rows = []
    for block in (0, 1, 2):
        seeds = [s for s in sorted(pairs) if not block or 1+int(pairs[s]["A"]["draw"])//4 == block]
        for kind in TYPES:
            group = [data[s, kind] for s in seeds]
            total = {f: sum(x[f] for x in group) for f in FIELDS}
            gap = [(x["P30_cost_cs"]-x["A_cost_cs"])/(100*x["vehicles"]) for x in group]
            n = total["vehicles"]
            rows.append(dict(block=block, vehicle_type=kind, schedules=len(group), **total,
                             A_mean_s=round(total["A_cost_cs"]/(100*n), 6),
                             P30_mean_s=round(total["P30_cost_cs"]/(100*n), 6),
                             pooled_P30_minus_A_s=round((total["P30_cost_cs"]-total["A_cost_cs"])/(100*n), 6),
                             equal_schedule_P30_minus_A_s=round(statistics.mean(gap), 6),
                             schedules_A_lower_mean=sum(v > 0 for v in gap),
                             schedules_P30_lower_mean=sum(v < 0 for v in gap),
                             A_lower_pct=round(100*total["A_lower"]/n, 4),
                             P30_lower_pct=round(100*total["P30_lower"]/n, 4)))
    return rows


def verify(xml=False, write=False):
    check(not write or xml, "--write requires --xml")
    pairs = panel(read(RUNS))
    path = REVIEW / "classes.csv"
    if xml:
        with ProcessPoolExecutor(max_workers=2) as pool:
            rows = [row for group in pool.map(extract, (pairs[s] for s in sorted(pairs))) for row in group]
    else:
        rows = read(path)
    data = validate(pairs, rows)
    result = summary(pairs, data)
    for target, records in ((path, rows), (REVIEW / "class_summary.csv", result)):
        expected = render(records)
        if write:
            target.write_text(expected, encoding="utf8", newline="\n")
        check(target.read_text(encoding="utf8") == expected, target.name)
    print("Checked", len(rows), "class cells across", len(pairs), "paired schedules and",
          sum(x["vehicles"] for x in result if not x["block"]), "matched vehicles.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xml", action="store_true")
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args()
    verify(options.xml, options.write)
