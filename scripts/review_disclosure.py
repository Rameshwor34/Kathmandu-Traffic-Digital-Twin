"""Post hoc disclosure of individual reruns, separate from the frozen batch test."""
import argparse
import csv
import io
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "research"
FILE = ROOT / "paper/review/disclosure.csv"
ARMS = ("F", "C", "A", "P", "W")
NAMES = dict(zip(("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal"), ARMS))


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(name):
    with (ROOT / f"results/robustness/{name}.csv").open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def panels():
    # Same schedules in the two historical panels. Replace P30 with P20 only.
    old = {}
    for r in read("r2/runs_high"):
        if r["arm"] != "webster_informed":
            key = r["seed"], NAMES[r["arm"]]
            check(key not in old, "duplicate prefix")
            old[key] = r
    for r in read("clearance/kathmandu"):
        key = r["seed"], NAMES[r["arm"]]
        check("end_mean_delay_s" not in old[key], "duplicate replay")
        check(all(old[key][f] == r[f] for f in ("mean_delay_s", "finished", "cohort",
                                                 "routes_sha256")), "replay mismatch")
        old[key] = r
    yield "original30", encode(old, 32, 601)
    for r in read("challenge/runs"):
        if r["timeout"] == "300":
            check(r["arm"] == "P20", "pressure interval")
            check(old[r["seed"], "P"]["arm"] == "max_pressure", "duplicate P20")
            old[r["seed"], "P"] = r
    check(all(v["arm"] == "P20" for (_, a), v in old.items() if a == "P"), "missing P20")
    yield "original20", encode(old, 32, 601)
    fresh = {}
    for r in read("prospective/runs"):
        key = r["seed"], r["arm"].replace("P30", "P")
        check(key not in fresh, "duplicate fresh input")
        fresh[key] = r
    yield "fresh30", encode(fresh, 8, 180001)


def encode(records, draws, start):
    # Rows store prefix delay (ms), open, end delay (ms), end open, n, restart steps, seed.
    z = np.zeros((9, draws, 2, 5, 7), dtype=np.int64)
    check(len(records) == np.prod(z.shape[:4]), "panel size")
    for k, d, r in np.ndindex(z.shape[:3]):
        seed = start + 2*(k*draws+d)+r
        pair = set()
        for a, name in enumerate(ARMS):
            v = records[str(seed), name]
            n = int(v["cohort"])
            pair.add((v["routes_sha256"], n))
            check(v["pattern"] == ("balanced", "north_south", "to_centre")[k//3]
                  and int(v.get("level_veh_h", v.get("level"))) == (1500, 2000, 2500)[k%3],
                  "case mismatch")
            check((int(v["draw"]), int(v["replicate"])) == (d, r), "draw mismatch")
            first = round(float(v["mean_delay_s"])*1000)
            left = n-int(v["finished"])
            end = round(float(v["end_mean_delay_s"])*1000) if left else first
            remaining = n-int(v["end_finished"]) if left else 0
            steps = int(v["end_stop_s"]) if left else 0
            check(n > 0 and 0 <= remaining <= left <= n and first <= end, "non-nested costs")
            check(not left or 3600 <= steps <= 7200, "restart accounting")
            check(not remaining or steps == 7200, "premature censoring")
            z[k, d, r, a] = first, left, end, remaining, n, steps, seed
        check(len(pair) == 1, "unpaired schedules")
    return z


def decision(available):
    """Return scores and exact adverse gap in units of 1/(2000*draws) s."""
    q = available[..., 0].sum(axis=2)
    pending = available[..., 1].any(axis=2)
    regret = (q - q.min(axis=2, keepdims=True)).sum(axis=1)
    m = regret.max(axis=0)
    a = int(m.argmin())
    if pending[..., a].any():
        return m, a, np.inf
    ceiling = np.where(pending, np.iinfo(np.int64).max, q).min(axis=2)
    floor = np.maximum(q-ceiling[..., None], 0).sum(axis=1).max(axis=0)
    gaps = regret[:, a, None]-np.maximum(regret, floor)
    return m, a, int(np.delete(gaps, a, axis=1).max())


def replay(z, rule):
    """Use only prefix fields and the outcomes of jobs already requested."""
    check(rule in ("batch", "fraction", "screen"), "unknown replay rule")
    current = z[..., :2].copy()
    queue = {a: [] for a in range(len(ARMS))}
    for key in zip(*np.nonzero(current[..., 1])):
        queue[key[-1]].append(key)
    for jobs in queue.values():
        jobs.sort(key=lambda k: (-Fraction(int(current[k][1]), int(z[k][4])), int(z[k][6])))
    permanent = set()
    chosen = []
    while True:
        m, a, gap = decision(current)
        left = {i for i, jobs in queue.items() if jobs}
        if gap < 0 or not left or (rule == "screen" and len(permanent) == len(ARMS)):
            return chosen
        # Defer permanently censored arms while some other arm still needs screening.
        candidates = (left-permanent or left) if rule == "screen" else left
        j = min(candidates, key=lambda i: (m[i], i))
        while queue[j]:
            key = queue[j].pop(0)
            chosen.append(key)
            current[key] = z[key][2:4]
            if current[key][1]:
                permanent.add(j)
            if rule != "batch":
                if decision(current)[2] < 0 or (rule == "screen" and j in permanent):
                    break


def report(study, block, z):
    scale = 2000*z.shape[1]
    eligible = list(zip(*np.nonzero(z[..., 1])))
    steps = int(z[..., 5].sum())
    _, winner, final_gap = decision(z[..., 2:4])
    attainable = final_gap < 0

    def summary(rule, keys):
        view = z[..., :2].copy()
        for key in keys:
            view[key] = z[key][2:4]
        m, a, gap = decision(view)
        permanent = {k[-1] for k in keys if z[k][3]}
        check(len(set(keys)) == len(keys) and all(z[k][1] > 0 for k in keys), "invalid job")
        if gap < 0:
            check(attainable and winner == a, "false certificate")
            result = ARMS[a]
        elif len(permanent) == len(ARMS):
            result = "impossible"
        elif len(keys) == len(eligible):
            result = "exhausted"
        else:
            result = "open"
        return dict(study=study, block=block, rule=rule, jobs=len(keys), total_jobs=len(eligible),
                    restart_steps=sum(int(z[k][5]) for k in keys), total_steps=steps,
                    candidate=ARMS[a], A_s=round(m[2]/scale, 7), P_s=round(m[3]/scale, 7),
                    gap_s=round(gap/scale, 7) if np.isfinite(gap) else "inf", result=result,
                    last_arm=ARMS[keys[-1][-1]] if keys else "", last_seed=z[keys[-1]][6] if keys else "")

    for rule in ("batch", "fraction", "screen"):
        row = summary(rule, replay(z, rule))
        check(row["result"] != "open", "invalid stop")
        yield row

    # Separate hindsight analysis. Any certificate must also hold at the full audit.
    if attainable:
        required = [k for k in eligible if k[-1] == winner]
        row = summary("required", required)
        yield row
        if row["result"] == "open":
            # One successful extra job proves minimal cardinality. No larger search.
            for key in eligible:
                if key[-1] != winner:
                    row = summary("witness", required+[key])
                    if row["result"] == ARMS[winner]:
                        yield row
                        break


def generate():
    rows = []
    for study, z in panels():
        for block, panel in enumerate((z, *np.split(z, 2, axis=1))):
            rows.extend(report(study, block, panel))
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def verify(write=False):
    data = generate()
    if write:
        FILE.write_text(data, encoding="utf8", newline="\n")
    check(FILE.read_text(encoding="utf8") == data, "disclosure.csv")
    print("Verified disclosure replays and hindsight checks on three panels and six blocks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    verify(parser.parse_args().write)
