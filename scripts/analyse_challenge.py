"""Adversarial KTDT analysis, independent integer implementation of the uncapped test.

Python 3.11+ and NumPy. The default command checks the committed tables.
"""
import argparse
import csv
import hashlib
import io
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from review_selection import CASES, check, worst_gap

DATA = Path(__file__).resolve().parents[1] / "research/results/robustness"
OUT = DATA / "challenge"
OLD = DATA / "clearance"
ARMS = ("F", "C", "A", "P30", "W")
CODES = dict(zip(("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal"), ARMS))
EXTRA = {(300, "P20"), (-1, "P20"), (-1, "A"), (-1, "P30")}
SOURCES = [DATA / "r2/runs_high.csv", OLD / "kathmandu.csv", OLD / "cologne.csv",
           OLD / "development.csv", OLD / "decisions.csv", OLD / "uncapped.csv",
           OUT / "plan.md", OUT / "stopping.md", OUT / "runs.csv", OUT / "cologne_exposure.csv"]


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def audit_run(r):
    for prefix in ("", "end_"):
        n, done, unfinished, outside = [int(r[prefix + k]) for k in
                                        ("cohort", "finished", "unfinished", "never_inserted")]
        check(n > 0 and done + unfinished + outside == n and min(done, unfinished, outside) >= 0,
              "invalid scheduled counts")
        check(0 <= float(r[prefix + "mean_delay_s"]) < 10000, "non-finite or implausible score")
        check(0 <= int(r[prefix + "teleports"]) <= int(r[prefix + "all_teleports"]), "teleports")
        check(0 <= int(r[prefix + "collisions"]) <= int(r[prefix + "all_collisions"]), "collisions")
    check(r["cohort"] == r["end_cohort"] and int(r["finished"]) <= int(r["end_finished"])
          and int(r["never_inserted"]) >= int(r["end_never_inserted"]), "completion mismatch")
    stop = int(r["end_stop_s"])
    check(int(r["stop_s"]) == 3600 and 3600 <= stop <= 7200, "stop")
    check(r["end_finished"] == r["cohort"] or stop == 7200, "premature stop")
    delta = float(r["end_mean_delay_s"]) - float(r["mean_delay_s"])
    check(delta >= -0.001001 and (r["finished"] != r["cohort"] or (delta == 0 and stop == 3600)),
          "invalid extension")
    check(r["teleports"] == r["end_teleports"] and r["collisions"] == r["end_collisions"]
          and int(r["end_all_teleports"]) >= int(r["all_teleports"]), "measurement changed")
    if "extra_s" in r:
        check(abs(float(r["extra_s"]) / n - delta) <= 0.001001, "trip deltas")
        if int(r["timeout"]) == -1:
            check(int(r["end_all_teleports"]) == 0, "unexpected teleport with timeout off")


def collect():
    index, seeds, replay, groups = {}, {}, {}, defaultdict(list)
    for r in read(OLD / "kathmandu.csv"):
        replay[r["seed"], r["arm"]] = r
    for origin, path in (("old", SOURCES[0]), ("new", OUT / "runs.csv")):
        for r in read(path):
            if origin == "old" and r["arm"] == "webster_informed":
                continue
            k = CASES.index((r["pattern"], int(r["level_veh_h"])))
            d, rep, seed = [int(r[f]) for f in ("draw", "replicate", "seed")]
            check(d in range(32) and rep in range(2) and seed == 601 + 64*k + 2*d + rep, "seed")
            pair = r["routes_sha256"], int(r["cohort"])
            check(len(pair[0]) == 64 and seeds.setdefault(seed, pair) == pair, "unpaired inputs")
            if origin == "old":
                arm, timeout = CODES[r["arm"]], 300
                if r["cohort"] != r["finished"]:
                    tail = replay.pop((r["seed"], r["arm"]))
                    check(all(tail[f] == r[f] for f in ("routes_sha256", "cohort", "finished",
                                                       "unfinished", "never_inserted", "mean_delay_s")),
                          "replay record")
                    r = tail
            else:
                arm, timeout = r["arm"], int(r["timeout"])
                check((timeout, arm) in EXTRA and r["key"] == f"challenge/{seed}/{arm}_{timeout}",
                      "unexpected schedule")
                groups[timeout, arm].append(r)
            if "end_stop_s" in r:
                audit_run(r)
            key = timeout, arm, k, d, rep
            check(key not in index, "duplicate record")
            index[key] = r
    check(not replay and len(index) == 5184 and len(seeds) == 576, "coverage")
    return index, groups


def panel(index, timeout, arms):
    # Integer milliseconds and integer counts. Axis order is case, draw, replicate, controller.
    z = np.empty((9, 32, 2, len(arms), 6), dtype=np.int64)
    for k, d, rep, a in np.ndindex(z.shape[:-1]):
        r = index[timeout, arms[a], k, d, rep]
        n = int(r["cohort"])
        def ms(key):
            v = 1000 * float(r[key])
            check(abs(v - round(v)) < 1e-6, "unexpected precision")
            return round(v)
        z[k, d, rep, a] = (ms("mean_delay_s"), n - int(r["finished"]),
                           ms("end_mean_delay_s") if "end_mean_delay_s" in r else ms("mean_delay_s"),
                           n - int(r.get("end_finished", r["finished"])), n,
                           int(r.get("end_stop_s", 3600)) if n > int(r["finished"]) else 0)
    return z


def losses(q):
    return (q - q.min(axis=2, keepdims=True)).sum(axis=1)


def unbounded(q, pending, a, b):
    """Exact supremum of M_a - M_b in paired ms summed across draws (same D per case)."""
    if pending[:, :, a].any():
        return np.inf
    # Every draw has at least one fixed policy. Raise all open rivals of b past it.
    fixed = np.where(pending, np.iinfo(np.int64).max, q).min(axis=2)
    floor = np.maximum(q[:, :, b] - fixed, 0).sum(axis=1).max()
    r = losses(q)
    return int((r[:, a] - np.maximum(r[:, b], floor)).max())


def certificate(q, pending, a):
    return max(unbounded(q, pending, a, b) for b in range(q.shape[2]) if b != a)


def choose(q, pending):
    m = losses(q).max(axis=0)
    a = int(m.argmin())
    gap = certificate(q, pending, a)
    return a, gap


def rounded(x):
    return "inf" if np.isinf(x) else round(float(x), 6)


def allocation(z, arms, policy):
    """Sequential masked replay. Only the stopping check can read previously revealed scores."""
    q = z[..., 0].sum(axis=2)
    missing = z[..., 1] > 0
    pending = missing.any(axis=2)
    counts = missing.sum(axis=(0, 1, 2))
    available = set(np.flatnonzero(counts))
    history = []
    while True:
        a, gap = choose(q, pending)
        if gap < 0 or not available:
            break
        order = losses(q).max(axis=0) if policy == "regret" else counts
        i = min(available, key=lambda j: (order[j], j))
        history.append(i)
        available.remove(i)
        q[..., i] = z[..., i, 2].sum(axis=2)
        pending[..., i] = (z[..., i, 3] > 0).any(axis=2)
    spent = int(z[..., history, 5].sum()) if history else 0
    return dict(order=policy, exposed="|".join(arms[i] for i in history),
                jobs=int(counts[history].sum()) if history else 0, total_jobs=int(counts.sum()),
                replay_steps=spent, all_steps=int(z[..., 5].sum()),
                result=arms[a] if gap < 0 else "unresolved", gap_s=rounded(gap/(2000*q.shape[1])))


def score(q, arms):
    r = losses(q).max(axis=0)
    win = q == q.min(axis=2, keepdims=True)
    votes = (win / win.sum(axis=2, keepdims=True)).sum(axis=(0, 1))
    total = q.sum(axis=(0, 1))
    def best(v):
        return "|".join(arms[i] for i in np.flatnonzero(v == v.min()))
    return votes, total, r, (best(-votes), best(total), best(r))


def evaluate(z, arms, group, tables):
    for block, part in enumerate([z, *np.split(z, 2, axis=1)]):
        tag = dict(group, block=block)
        scale = 2000 * part.shape[1]
        for policy in ("regret", "fewest"):
            outcome = allocation(part, arms, policy)
            tables["allocation"].append(dict(tag, **outcome))
        for offset, h in ((0, 3600), (2, 7200)):
            q = part[..., offset].sum(axis=2)
            f = (part[..., offset+1] / part[..., 4]).mean(axis=2)
            a, gap = choose(q, f > 0)
            votes, total, m, picks = score(q, arms)
            x = q / 2000
            caps = {}
            for cap in (300, 1200, 3600):
                caps[f"gap_{cap}_s"] = rounded(max(worst_gap(x, x + cap*f, a, b).max()
                                                    for b in range(len(arms)) if b != a))
            if not np.isinf(gap):
                u = np.where(f > 0, np.maximum(x, x[..., a, None]), x)
                v = max(worst_gap(x, u, a, b).max() for b in range(len(arms)) if b != a)
                check(abs(v - gap/scale) < 1e-8, "finite clipping disagreement")
            tables["choices"].append(dict(tag, horizon=h, wins=picks[0], mean=picks[1], regret=picks[2],
                                          **caps, uncapped_gap_s=rounded(gap/scale)))
            for i, arm in enumerate(arms):
                pending = part[..., i, offset+1]
                tables["scores"].append(dict(tag, horizon=h, arm=arm, wins=rounded(votes[i]),
                                            delay_s=rounded(total[i]/(len(part)*scale)),
                                            regret_s=rounded(m[i]/scale), open_trips=int(pending.sum()),
                                            open_runs=int((pending > 0).sum())))
            if h == 7200:
                for row in tables["allocation"][-2:]:
                    check(row["result"] == (arms[a] if gap < 0 else "unresolved"), "stopping error")
            if block == 0:
                diagnostics(part, offset, arms, dict(tag, horizon=h), tables)


def diagnostics(z, offset, arms, tag, tables):
    """Outcome variation within a fixed panel. No deletion is used for the main decisions."""
    q = z[..., offset].sum(axis=2)
    vs, delay, r, picks = score(q, arms)
    def names(a):
        return "|".join(arms[i] for i in np.flatnonzero(np.isclose(a, a.min(), atol=1e-10, rtol=0)))
    # Fit the reference on the other route replicate. Ties get equal weight.
    split = z[..., offset].astype(float) / 1000
    mask = split == split.min(axis=-1, keepdims=True)
    ref = (split * mask[:, :, ::-1]).sum(axis=-1) / mask[:, :, ::-1].sum(axis=-1)
    cross = (split - ref[..., None]).mean(axis=(1, 2)).max(axis=0)
    weighted = (split * z[..., 4]).sum(axis=(0, 1, 2)) / z[..., 4].sum(axis=(0, 1, 2))
    absolute = q.mean(axis=1).max(axis=0) / 2000
    scenario = q.mean(axis=1) / 2000
    case_ref = (scenario - scenario.min(axis=1, keepdims=True)).max(axis=0)
    for rule, x in (("cross_fit", cross), ("vehicle_mean", weighted),
                    ("worst_delay", absolute), ("case_reference", case_ref)):
        for i, arm in enumerate(arms):
            tables["references"].append(dict(tag, rule=rule, best=names(x), arm=arm, score_s=rounded(x[i])))
    winners = q == q.min(axis=2, keepdims=True)
    votes = winners / winners.sum(axis=2, keepdims=True)
    reg = q - q.min(axis=2, keepdims=True)
    for mode in ("case", "draw", "replicate"):
        counts = [Counter(), Counter(), Counter()]
        if mode == "case":
            variants = (score(np.delete(q, k, axis=0), arms)[3] for k in range(len(q)))
        elif mode == "replicate":
            variants = (score(z[:, :, i, :, offset], arms)[3] for i in range(2))
        else:
            def omit_draw():
                for k, d in np.ndindex(q.shape[:2]):
                    remain = np.ones(q.shape[:2])
                    remain[k, d] = 0
                    remain /= remain.sum(axis=1, keepdims=True)
                    w = remain[..., None]
                    yield (names(-(votes*w).sum(axis=(0, 1))), names((q*w).sum(axis=(0, 1))),
                           names((reg*w).sum(axis=1).max(axis=0)))
            variants = omit_draw()
        for selections in variants:
            for i, value in enumerate(selections):
                counts[i][value] += 1
        for i, rule in enumerate(("wins", "mean", "regret")):
            for name, count in sorted(counts[i].items()):
                tables["influence"].append(dict(tag, omit=mode, rule=rule, original=picks[i],
                                                selected=name, count=count, total=counts[i].total()))


def cologne(tables):
    dev = list(read(OLD / "development.csv"))
    rows = list(read(OLD / "cologne.csv"))
    arms = (*ARMS, "V")
    codes = dict(CODES, webster="W", adaptive="V")
    chosen = {}
    for arm in sorted({r["arm"] for r in dev}):
        g = [r for r in dev if r["arm"] == arm]
        for omit in (0, *range(94101, 94107)):
            costs = [sum(round(float(r["mean_delay_s"])*1000) for r in g
                         if int(r["candidate"]) == j and int(r["seed"]) != omit) for j in range(3)]
            j = int(np.argmin(costs))
            if not omit:
                chosen[arm] = j
            tables["development"].append(dict(arm=arm, omitted=omit, chosen=j, full=chosen[arm],
                                              gap_to_second_s=rounded((sorted(costs)[1]-min(costs)) /
                                                                      (5000 if omit else 6000))))
    z = np.zeros((3, 16, 2, 6, 6), dtype=np.int64)
    for r in rows:
        k = (0.75, 1.0, 1.25).index(float(r["level"]))
        i = arms.index(codes[r["arm"]])
        check(chosen[r["arm"]] == int(r["candidate"]), "external candidate")
        d, rep, n = int(r["draw"]), int(r["replicate"]), int(r["cohort"])
        audit_run(r)
        z[k, d, rep, i] = (round(1000*float(r["mean_delay_s"])), n - int(r["finished"]),
                            round(1000*float(r["end_mean_delay_s"])), n - int(r["end_finished"]),
                            n, int(r["end_stop_s"]) if int(r["finished"]) < n else 0)
    check((z[..., 4] > 0).all() and (z[..., 4] == z[..., 4:5, 4]).all(), "external panel")
    for n in (5, 6):
        for offset, h in ((0, 3600), (2, 7200)):
            diagnostics(z[..., :n, :], offset, arms[:n],
                        dict(city="c8", families=n, timeout=300, interval=30, block=0, horizon=h), tables)
    events = {r["key"]: r for r in read(OUT / "cologne_exposure.csv")}
    check(len(events) == len(rows), "external event files")
    for arm in chosen:
        group = [r for r in rows if r["arm"] == arm]
        stats = Counter()
        for r in group:
            event = events[r["key"]]
            check(int(event["starts"]) == int(r["all_teleports"]), "teleport mismatch")
            stats.update({k: int(v) for k, v in event.items() if k != "key"})
            stats["affected_runs"] += int(r["all_teleports"]) > 0
        tables["col_diagnostics"].append(dict(arm=arm, **dict(stats)))


def compute():
    index, groups = collect()
    tables = defaultdict(list)
    for timeout, interval in itertools.product((300, -1), (30, 20)):
        pair = ("A", f"P{interval}")
        for arms in (pair, (*ARMS[:3], pair[1], "W")) if timeout == 300 else (pair,):
            group = dict(city="kt", families=len(arms), timeout=timeout, interval=interval)
            evaluate(panel(index, timeout, arms), arms, group, tables)
    for (timeout, arm), rows in sorted(groups.items()):
        for prefix, h in (("", 3600), ("end_", 7200)):
            totals = {k: sum(int(r[prefix + k]) for r in rows) for k in
                      ("cohort", "finished", "unfinished", "never_inserted", "all_teleports",
                       "all_collisions", "signal_violations", "short_all_red", "unsafe_warnings",
                       "detector_warnings", "unvisited")}
            tables["quality"].append(dict(arm=arm, timeout=timeout, horizon=h, runs=len(rows), **totals))
    cologne(tables)
    return tables


def render(rows):
    s = io.StringIO()
    writer = csv.DictWriter(s, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return s.getvalue()


def main(write=False):
    digests = {str(f.relative_to(DATA).as_posix()): hashlib.sha256(
        f.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for f in SOURCES}
    outputs = {"inputs.json": json.dumps(digests, sort_keys=True, indent=2) + "\n"}
    if not write:
        check(outputs["inputs.json"] == (OUT / "inputs.json").read_text(), "input digest")
    tables = compute()
    outputs.update({name + ".csv": render(rows) for name, rows in tables.items()})
    for name, content in outputs.items():
        f = OUT / name
        if write:
            f.write_text(content, encoding="utf-8", newline="\n")
        check(f.read_text(encoding="utf-8") == content, "inconsistent " + name)
    print(len(digests), "inputs and", sum(len(t) for t in tables.values()), "derived records verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
