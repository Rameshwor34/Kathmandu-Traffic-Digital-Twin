"""Reconstruct paired transfer and horizon results without SUMO (Python 3.11+, NumPy)."""
import argparse
import csv
import hashlib
import io
import itertools
import json
from collections import Counter, defaultdict

import numpy as np

from review_selection import ARMS, CASES, DATA, check, scores, worst_gap

OUT = DATA / "clearance"
LEVELS = (0.75, 1.0, 1.25)
EXTERNAL = (*ARMS[:4], "webster", "adaptive")
R2 = DATA / "r2/runs_high.csv"
INPUTS = ["plan.md", "preflight.csv", "template.json", "development.csv", "cologne.csv", "stage_audit.csv",
          "kathmandu.csv", "kathmandu_trips.csv", "interventions.csv"]


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f)


def validate(r, prefix=""):
    n, done, pending, absent = [int(r[prefix + k]) for k in
                                ("cohort", "finished", "unfinished", "never_inserted")]
    check(n > 0 and n == done + pending + absent and min(done, pending, absent) >= 0, "cohort")
    x = float(r[prefix + "mean_delay_s"])
    check(np.isfinite(x) and x >= 0 and abs(1000 * x - round(x * 1000)) < 1e-6, "cost")
    return x, (pending + absent) / n


def dev(rows):
    cells, pairs, grid = set(), {}, defaultdict(list)
    for r in rows:
        level, rep, seed = float(r["level"]), int(r["replicate"]), int(r["seed"])
        arm, j = r["arm"], int(r["candidate"])
        check(arm in EXTERNAL and j in range(3) and rep in range(2)
              and seed == 94101 + 2 * LEVELS.index(level) + rep, "development seed")
        check((arm, j, seed) not in cells, "repeated development run")
        cells.add((arm, j, seed))
        token = r["routes_sha256"], r["cohort"], r["vehicles"]
        check(pairs.setdefault(seed, token) == token and float(r["volume"]) == 1
              and float(r["tilt"]) == 0, "unpaired development")
        grid[arm, j].append(validate(r)[0])
    check(len(cells) == 108, "incomplete tuning")
    table, selected = [], {}
    for arm in EXTERNAL:
        means = [sum(round(x * 1000) for x in grid[arm, j]) / 6000 for j in range(3)]
        selected[arm] = min(range(3), key=means.__getitem__)
        for j in range(3):
            table.append(dict(arm=arm, candidate=j, mean_s=round(means[j], 6),
                              chosen=int(j == selected[arm])))
    return selected, table


def audit_stages(rows, audit):
    needed = Counter({r["key"]: int(r["unvisited"]) for r in rows})
    check(needed == Counter(r["key"] for r in audit), "stage visit audit")
    check(all(int(r["stages"]) == 25 and (r["arm"] != "actuated" or int(r["loop_lanes"]) > 0)
              for r in rows), "Cologne signal layout")


def assemble(city, rows, selected=None):
    local = city == "kt"
    arms = ARMS if local else EXTERNAL
    size = 32 if local else 16
    cases = CASES if local else LEVELS
    shape = (len(cases), size, 2, len(arms))
    data = np.full((*shape, 4), np.nan)
    pairs, lhs = {}, {}
    for row in rows:
        case = (row["pattern"], int(row["level_veh_h"])) if local else float(row["level"])
        k, d, rep = cases.index(case), int(row["draw"]), int(row["replicate"])
        arm = row["arm"]
        i = arms.index(arm)
        seed = int(row["seed"])
        check(0 <= d < size and rep in range(2)
              and seed == (601 if local else 95101) + 2 * (k * size + d) + rep, "seed mismatch")
        token = row["routes_sha256"], int(row["cohort"]), row.get("vehicles")
        check(len(token[0]) == 64 and pairs.setdefault(seed, token) == token, "unpaired inputs")
        if not local:
            check(int(row["candidate"]) == selected[arm], "evaluation leakage")
            u = (float(row["volume"]) - 0.7) / 0.6, (float(row["tilt"]) + 0.25) / 0.5
            check(all(0 <= p < 1 for p in u) and lhs.setdefault((k, d), u) == u, "draw mismatch")
        x, f = validate(row)
        y, g = validate(row, "end_") if "end_cohort" in row else (x, f)
        check(g <= f and y + 0.001001 >= x and (f or (x == y and g == 0)), "horizon mismatch")
        check(np.isnan(data[k, d, rep, i, 0]), "duplicate cell")
        data[k, d, rep, i] = round(1000 * x), f, round(1000 * y), g
    check(np.isfinite(data).all(), "incomplete panel")
    if not local:
        for k, start, col in itertools.product(range(3), (0, 8), (0, 1)):
            check(sorted(int(8 * lhs[k, d][col]) for d in range(start, start + 8))
                  == list(range(8)), "invalid Latin hypercube")
    data[..., [0, 2]] /= 1000
    return data


def kathmandu(rows):
    original = {(r["seed"], r["arm"]): r for r in read(R2) if r["arm"] in ARMS}
    need = {key for key, r in original.items() if r["finished"] != r["cohort"]}
    check(len(rows) == len(need) == 843, "replay count")
    for r in rows:
        key = r["seed"], r["arm"]
        check(key in need, "unexpected replay")
        need.remove(key)
        old = original[key]
        for field in ("pattern", "level_veh_h", "draw", "replicate", "cohort", "finished",
                      "unfinished", "never_inserted", "routes_sha256", "teleports", "collisions",
                      "short_all_red", "signal_violations"):
            check(old[field] == r[field], "replay mismatch " + field)
        check(abs(float(old["mean_delay_s"]) - float(r["mean_delay_s"])) <= 0.001001, "mean")
        old.update({k: v for k, v in r.items() if k.startswith("end_")})
    return list(original.values())


def tails(rows, path):
    record = {r["key"]: r for r in rows}
    sums = Counter()
    status = Counter()
    seen = set()
    costs = defaultdict(list)
    if path.exists():
        for r in read(path):
            k, v, x = r["key"], r["vehicle"], float(r["extra_s"])
            check(k in record and (k, v) not in seen and np.isfinite(x) and x >= -0.02,
                  "invalid trip residual")
            seen.add((k, v))
            check(r["initial"] in ("unfinished", "outside")
                  and r["final"] in ("unfinished", "outside", "finished"), "trip status")
            check(r["initial"] != "unfinished" or r["final"] != "outside", "lost vehicle")
            sums[k] += x
            status[k, "initial", r["initial"]] += 1
            status[k, "final", r["final"]] += 1
            costs[record[k]["arm"]].append(x)
    for k, row in record.items():
        n = int(row["cohort"])
        check(n == int(row["end_cohort"]) and 3600 <= int(row["end_stop_s"]) <= 7200,
              "stop or cohort changed")
        for phase, prefix in (("initial", ""), ("final", "end_")):
            for state, field in (("unfinished", "unfinished"), ("outside", "never_inserted")):
                check(status[k, phase, state] == int(row[prefix + field]), "status count")
        delta = float(row["end_mean_delay_s"]) - float(row["mean_delay_s"])
        check(abs(sums[k] / n - delta) <= 0.001001, "trip sum mismatch")
    return costs


def decision_table(city, arms, x, horizon):
    blocks = np.split(x, 2, axis=1)
    for b, train in enumerate([x, *blocks]):
        values = scores(train)
        held = scores(blocks[2 - b]) if b else None
        for i, arm in enumerate(arms):
            row = dict(city=city, families=len(arms), horizon=horizon, block=b, arm=arm)
            for k, v in values.items():
                opt = v.max() if k == "wins" else v.min()
                row[k] = round(float(v[i]), 6)
                row["best_" + k] = int(abs(v[i] - opt) < 1e-10)
                row["held_" + k] = round(float(held[k][i]), 6) if b else ""
            yield row


def reductions(table):
    groups = defaultdict(list)
    for r in table:
        if r["block"]:
            groups[tuple(r[k] for k in ("city", "families", "horizon", "block"))].append(r)
    for (city, n, h, b), rows in groups.items():
        for w in rows:
            for m in rows:
                if w["best_wins"] and m["best_max_regret_s"]:
                    delta = round(w["held_max_regret_s"] - m["held_max_regret_s"], 6)
                    yield dict(city=city, families=n, horizon=h, train=b, test=3 - b,
                               wins=w["arm"], minimax=m["arm"], held_reduction_s=delta,
                               reaches_2s=int(delta >= 2))


def crossing(q, frac, a, margin):
    """First cap admitting an adverse gap of margin, to 0.01 s within the studied range."""
    def adverse(cap):
        upper = q + cap * frac
        return max(worst_gap(q, upper, a, b).max() for b in range(q.shape[-1]) if a != b)

    if adverse(3600) < margin:
        return ">3600"
    low, high = 0.0, 3600.0
    for _ in range(32):
        mid = (low + high) / 2
        if adverse(mid) < margin:
            low = mid
        else:
            high = mid
    return round(high, 2)


def summarize(city, data, arms, residual, decisions, bounds, distribution, thresholds):
    # Average per-run fractions and costs with equal weights for both route replicates.
    x, f, y, g = data.mean(axis=2).transpose(3, 0, 1, 2)
    # Restore exact half-millisecond ties after averaging.
    x, y = np.round(x * 2000) / 2000, np.round(y * 2000) / 2000
    for i, arm in enumerate(arms):
        z = residual[arm]
        row = dict(city=city, arm=arm, trips=len(z), cells=int((f[..., i] > 0).sum()),
                   open_cells=int((g[..., i] > 0).sum()))
        for p in (0, 50, 95, 99, 100):
            row[f"p{p}_s"] = round(float(np.percentile(z, p)), 3) if z else ""
        for cap in (300, 1200, 3600):
            row[f"trips_gt_{cap}"] = sum(t > cap for t in z)
            # Mean scores are recorded to 1 ms. Mark ambiguous boundary cells separately.
            excess = y[..., i] - x[..., i] - cap * f[..., i]
            row[f"cells_gt_{cap}"] = int((excess > 0.001001).sum())
            row[f"border_{cap}"] = int(((f[..., i] > 0) & (abs(excess) <= 0.001001)).sum())
        distribution.append(row)
    for n in range(5, len(arms) + 1):
        for horizon, panel, frac in ((3600, x, f), (7200, y, g)):
            q = panel[:, :, :n]
            decisions.extend(decision_table(city, arms[:n], q, horizon))
            a = int(scores(q)["max_regret_s"].argmin())
            thresholds.append(dict(city=city, families=n, horizon=horizon, minimax=arms[a],
                                   tie_cap_s=crossing(q, frac[:, :, :n], a, 0.0),
                                   loss_2s_cap_s=crossing(q, frac[:, :, :n], a, 2.0)))
            for cap in (0, 300, 1200, 3600):
                upper = q + cap * frac[:, :, :n]
                gap, rival = max((float(worst_gap(q, upper, a, b).max()), arms[b])
                                 for b in range(n) if b != a)
                bounds.append(dict(city=city, families=n, horizon=horizon, cap=cap,
                                   minimax=arms[a], rival=rival, gap_s=round(gap, 6)))


def uncapped(q, frac, arms, city, horizon):
    """Post hoc certificates when an arm is entirely observed. No upper cap on its rivals."""
    for block, (x, p) in enumerate([(q, frac), *zip(np.split(q, 2, axis=1), np.split(frac, 2, axis=1))]):
        regret = scores(x)["max_regret_s"]
        a = int(regret.argmin())
        if (p[..., a] > 0).any():
            continue
        floors = np.maximum(x - x[..., a, None], 0).mean(axis=1).max(axis=0)
        # At a fixed cost for a, the minimum of a draw cannot exceed its cost.
        # Clip any raised entry at that cost (or its own lower limit if higher).
        # This leaves all draw minima unchanged and can only lower rival regret.
        upper = np.where(p > 0, np.maximum(x, x[..., a, None]), x)
        for b, arm in enumerate(arms):
            if b == a:
                continue
            gap = float(worst_gap(x, upper, a, b).max())
            check(regret[a] - regret[b] - 1e-8 <= gap <= regret[a] - floors[b] + 1e-8,
                  "invalid uncapped certificate")
            yield dict(city=city, families=len(arms), horizon=horizon, block=block, choice=arms[a],
                       rival=arm, choice_ceiling_s=round(float(regret[a]), 6),
                       rival_floor_s=round(float(floors[b]), 6), sharp_gap_s=round(gap, 6))


def curve(data, costs):
    """Post hoc display of individual increments and worst-case gaps, at each horizon."""
    x, f, y, g = data.mean(axis=2).transpose(3, 0, 1, 2)
    observed = {a: np.sort(costs[a]) for a in ARMS}
    for cap in range(0, 3601, 30):
        row = dict(cap=cap)
        for arm, z in observed.items():
            row[arm] = len(z) - int(np.searchsorted(z, cap, side="right"))
        for label, q, frac in (("initial", x, f), ("extended", y, g)):
            a = int(scores(q)["max_regret_s"].argmin())
            upper = q + cap * frac
            gap = max(worst_gap(q, upper, a, b).max() for b in range(5) if b != a)
            row[label] = round(float(gap), 6)
        yield row


def quality(group, rows):
    for arm in sorted({r["arm"] for r in rows}):
        sample = [r for r in rows if r["arm"] == arm]
        for prefix in (("",) if group == "development" else ("", "end_")):
            result = dict(group=group, arm=arm, horizon=7200 if prefix else 3600, runs=len(sample))
            result["open_runs"] = sum(r[prefix + "cohort"] != r[prefix + "finished"] for r in sample)
            for key in ("cohort", "unfinished", "never_inserted", "teleports", "collisions",
                        "all_teleports", "all_collisions", "signal_violations", "short_all_red",
                        "detector_warnings", "unsafe_warnings", "missing_coverage", "unvisited"):
                result[key] = sum(int(r[prefix + key]) for r in sample)
            yield result


def interventions(groups, logs):
    """Each extended run has a cumulative second log. Count it once per policy horizon."""
    lookup = {(r["key"], int(r["horizon"])): r for r in logs}
    check(len(lookup) == len(logs), "duplicate log")
    seen = set()
    totals = defaultdict(Counter)
    for name, rows in groups:
        for row in rows:
            for h in ((3600,) if name == "development" else (3600, 7200)):
                key = row["key"], 3600 if row["cohort"] == row["finished"] else h
                seen.add(key)
                log = lookup[key]
                values = {k: int(v) for k, v in log.items() if k not in ("key", "horizon")}
                n = int(row[("end_" if h == 7200 else "") + "all_teleports"])
                check(sum(values[k] for k in ("yield_events", "jam", "wrong_lane")) == n
                      and 0 <= values["pending_vehicles"] <= values["cohort_vehicles"]
                      <= values["cohort_starts"] <= n, "log mismatch")
                totals[name, h, row["arm"]].update(values)
    check(seen == set(lookup), "unexpected log")
    return [dict(group=g, horizon=h, arm=a, **dict(counts))
            for (g, h, a), counts in sorted(totals.items())]


def render(rows):
    s = io.StringIO()
    w = csv.DictWriter(s, list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return s.getvalue()


def build():
    development = list(read(OUT / "development.csv"))
    evaluation = list(read(OUT / "cologne.csv"))
    replay = list(read(OUT / "kathmandu.csv"))
    selected, settings = dev(development)
    audit_stages(development + evaluation, list(read(OUT / "stage_audit.csv")))
    decisions, bounds, distribution, thresholds = [], [], [], []
    certificates = []
    for city, rows, arms, name in (("kt", replay, ARMS, "kathmandu"),
                                   ("c8", evaluation, EXTERNAL, "cologne")):
        costs = tails(rows, OUT / (name + "_trips.csv"))
        data = assemble(city, kathmandu(rows) if city == "kt" else rows, selected)
        summarize(city, data, arms, costs, decisions, bounds, distribution, thresholds)
        for n in range(5, len(arms) + 1):
            for idx, h in ((0, 3600), (2, 7200)):
                values = data[:, :, :, :n].mean(axis=2)
                certificates.extend(uncapped(values[..., idx], values[..., idx + 1], arms[:n], city, h))
        if city == "kt":
            display = list(curve(data, costs))
    groups = (("development", development), ("c8", evaluation), ("kt_replay", replay))
    diagnostics = [x for g, rows in groups for x in quality(g, rows)]
    events = interventions(groups, list(read(OUT / "interventions.csv")))
    return {"tuning.csv": settings, "decisions.csv": decisions, "held.csv": list(reductions(decisions)),
            "thresholds.csv": thresholds, "bounds.csv": bounds, "residuals.csv": distribution,
            "quality.csv": diagnostics, "events.csv": events, "curve.csv": display, "uncapped.csv": certificates}


def ledger(tables):
    entries = [
        ("H01", "Candidate selection and signal eligibility", "tuning.csv",
         lambda r: r["chosen"], ("arm", "candidate", "mean_s"), "plan.md preflight.csv template.json"),
        ("H02", "Cologne results and Table 8", "decisions.csv",
         lambda r: r["city"] == "c8" and r["horizon"] == 3600 and (not r["block"] or r["best_max_regret_s"]),
         ("families", "block", "arm", "wins", "mean_delay_s", "max_regret_s"), "held.csv"),
        ("H03", "Cologne stage use and interventions", "quality.csv", lambda r: r["group"] == "c8",
         ("horizon", "arm", "open_runs", "unfinished", "all_teleports", "unvisited"),
         "stage_audit.csv events.csv"),
        ("H04", "Kathmandu outcomes at both horizons", "decisions.csv",
         lambda r: r["city"] == "kt" and (not r["block"] or r["best_wins"] or r["best_max_regret_s"]),
         ("horizon", "block", "arm", "wins", "mean_delay_s", "max_regret_s"), "held.csv"),
        ("H05", "Outstanding trips and observed cost increments", "residuals.csv",
         lambda r: r["city"] == "kt",
         ("arm", "trips", "cells", "open_cells", "trips_gt_300", "trips_gt_1200",
          "trips_gt_3600", "cells_gt_300", "cells_gt_1200", "cells_gt_3600"),
         "quality.csv events.csv"),
        ("H06", "Sensitivity conditional on outstanding trips", "thresholds.csv",
         lambda r: r["city"] == "kt",
         ("horizon", "minimax", "tie_cap_s", "loss_2s_cap_s"), "curve.csv bounds.csv"),
        ("H07", "Post hoc unbounded residual comparison", "uncapped.csv",
         lambda r: not r["block"] and r["families"] == 5,
         ("city", "horizon", "choice", "rival", "choice_ceiling_s", "rival_floor_s", "sharp_gap_s"),
         "decisions.csv residuals.csv"),
    ]
    for claim, scope, file, include, keys, supporting in entries:
        values = [{k: r[k] for k in keys} for r in tables[file] if include(r)]
        yield dict(claim_id=claim, scope=scope, source=file, supporting=supporting,
                   sha256=hashlib.sha256(render(tables[file]).encode()).hexdigest(),
                   report_values=json.dumps(values, separators=(",", ":")))


def main(write=False):
    paths = [R2, *(OUT / file for file in INPUTS)]
    if (OUT / "cologne_trips.csv").exists():
        paths.append(OUT / "cologne_trips.csv")
    digest = {path.relative_to(DATA).as_posix(): hashlib.sha256(
        path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for path in paths}
    manifest = OUT / "inputs.json"
    if not write:
        check(digest == json.loads(manifest.read_text()), "changed inputs")
    tables = build()
    tables["claims.csv"] = list(ledger(tables))
    for name, rows in tables.items():
        path = OUT / name
        if write:
            path.write_text(render(rows), encoding="utf-8", newline="\n")
        check(path.read_text(encoding="utf-8") == render(rows), "changed output " + name)
    if write:
        manifest.write_text(json.dumps(digest, indent=2) + "\n")
    print(len(paths), "inputs and", sum(map(len, tables.values())), "derived rows verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    main(parser.parse_args().write)
