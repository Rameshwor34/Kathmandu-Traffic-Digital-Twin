"""Recompute every answer of the open-question study from the committed runs. See open/plan.md.

Needs numpy only. Without options it checks the committed summary, with --write it replaces it.
Steps whose table does not exist yet are left out.
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "research/results/robustness/open"
R2, R3 = OUT.parent / "r2", OUT.parent / "r3"
BOOT, FLIPS, SEED = 10000, 100000, 270601
CLASSES = ("motorcycle", "passenger_car", "tempo", "bus", "truck")
OCCUPANCY = dict(motorcycle=(1.0, 1.8), passenger_car=(1.2, 3), tempo=(4, 11), bus=(15, 50), truck=(1, 2))
LOSSES, STAKES = (20, 40), (0.2, 0.4, 0.6, 0.8)


def read(path):
    with Path(path).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def panel(rows, value=lambda r: float(r["mean_delay_s"]), unit="draw"):
    """Arm to an array of case by unit, averaging the schedules of a unit."""
    cases = sorted({(r["pattern"], int(r["level_veh_h"])) for r in rows})
    cells, routes = defaultdict(list), {}
    for r in rows:
        key = (r["pattern"], int(r["level_veh_h"]))
        if routes.setdefault((key, r["seed"], r.get("share")), r["routes_sha256"]) != r["routes_sha256"]:
            raise ValueError("unpaired routes")
        cells[r["arm"], cases.index(key), int(r[unit])].append(value(r))
    size = {len(v) for v in cells.values()}
    if len(size) != 1:
        raise ValueError("incomplete runs")
    out = {}
    for arm in {k[0] for k in cells}:
        out[arm] = np.array([[np.mean(cells[arm, c, u]) for u in sorted({k[2] for k in cells if k[1] == c})]
                             for c in range(len(cases))])
    return cases, out


def compare(first, second, level=0.95):
    d = first - second
    rng = np.random.default_rng(SEED)
    c, n = d.shape
    boot = np.take_along_axis(d[None], rng.integers(0, n, (BOOT, c, n)), axis=2).mean(axis=(1, 2))
    signs = rng.choice((-1.0, 1.0), (FLIPS, c * n))
    flips = np.abs(signs @ d.ravel()) / d.size
    tail = (1 - level) / 2
    return dict(mean_s=round(float(d.mean()), 3), interval_s=[round(float(x), 3) for x in np.quantile(boot, (tail, 1 - tail))],
                p=round(float((1 + (flips >= abs(d.mean()) - 1e-12).sum()) / (1 + FLIPS)), 5),
                units_lower=int((d < 0).sum()), units=d.size, median_s=round(float(np.median(d)), 3),
                by_case_s=[round(float(x), 2) for x in d.mean(axis=1)])


def holm(tests):
    """Adjusted p-values in place, for one question's primary tests."""
    order, top = sorted(tests, key=lambda k: tests[k]["p"]), 0.0
    for i, k in enumerate(order):
        top = max(top, min(1.0, (len(order) - i) * tests[k]["p"]))
        t = tests[k]
        t["p_holm"] = round(top, 5)
        t["useful"] = bool(top < 0.05 and abs(t["mean_s"]) >= 2 and t["interval_s"][0] * t["interval_s"][1] > 0)
    return tests


def quality(rows, arm="arm"):
    total = defaultdict(lambda: dict.fromkeys(("runs", "unfinished", "never_inserted", "teleports", "collisions",
                                               "signal_violations", "short_all_red"), 0))
    for r in rows:
        if int(r["finished"]) + int(r["unfinished"]) + int(r["never_inserted"]) != int(r["cohort"]):
            raise ValueError("lost vehicles")
        total[r[arm]]["runs"] += 1
        for k in total[r[arm]]:
            if k != "runs":
                total[r[arm]][k] += int(r[k])
    return dict(sorted(total.items()))


def evaluation():
    rows = read(OUT / "evaluation.csv")
    cases, x = panel(rows)
    if any(v.shape != (9, 16) for v in x.values()):
        raise ValueError("evaluation design")
    # Up to 300 more seconds for every trip that had not finished, all charged to one side.
    _, still = panel(rows, lambda r: 300 * (int(r["unfinished"]) + int(r["never_inserted"])) / int(r["cohort"]))
    out = dict(cases=[f"{p}_{v}" for p, v in cases], means_s={a: round(float(v.mean()), 3) for a, v in sorted(x.items())})

    def tests(pairs):
        return {f"{a} - {b}": dict(compare(x[a], x[b]), open_trip_range_300s=[
            round(float((x[a] - x[b] - still[b]).mean()), 3), round(float((x[a] - x[b] + still[a]).mean()), 3)]) for a, b in pairs}
    out["A"] = dict(primary=holm(tests([("webster_own", "webster_truth"), ("webster_shared", "webster_truth")])),
                    days=tests([(f"webster_days{d}", "webster_truth") for d in (1, 2, 3, 5)]),
                    more_days=tests([(f"webster_days{d}", "webster_days1") for d in (2, 3, 5)]))
    both = ("actuated", "max_pressure")
    out["D"] = dict(primary=holm(tests([(f"{f}_retuned{r}", f"{f}_loss{r}") for r in LOSSES for f in both])),
                    loss=tests([(f"{f}_loss{r}", f) for r in LOSSES for f in both]),
                    between=tests([("actuated", "max_pressure")] + [(f"actuated_{k}{r}", f"max_pressure_{k}{r}")
                                                                   for k in ("loss", "retuned") for r in LOSSES]),
                    against_fixed=tests([(f"{f}_{k}{r}", "webster_truth") for f in both for k in ("loss", "retuned") for r in LOSSES]))
    out["E"] = dict(primary=holm(tests([(f"{f}_outage{r}", f"{f}_loss{r}") for r in LOSSES for f in both])),
                    between=tests([(f"actuated_outage{r}", f"max_pressure_outage{r}") for r in LOSSES]),
                    against_fixed=tests([(f"{f}_outage{r}", "webster_truth") for f in both for r in LOSSES]))
    groups = {}
    for name, kinds in (("motorcycles", CLASSES[:1]), ("others", CLASSES[1:])):
        _, y = panel(rows, lambda r: sum(float(r["delay_" + k]) for k in kinds) / max(1, sum(int(r["n_" + k]) for k in kinds)))
        groups[name] = {f: dict(motorcycle_minus_random=compare(y[f"{f}_bikes20"], y[f"{f}_loss20"]),
                                motorcycle_minus_perfect=compare(y[f"{f}_bikes20"], y[f])) for f in both}
    out["F"] = dict(primary=holm(tests([(f"{f}_bikes20", f"{f}_loss20") for f in both])), by_class=groups)
    out["I"] = dict(primary=holm(tests([("forecast", "actuated"), ("forecast_loss20", "actuated_loss20")])),
                    against_pressure=tests([("forecast", "max_pressure"), ("forecast_loss20", "max_pressure_loss20")]))
    out["M"] = compare(x["second_pressure"], x["max_pressure"], 0.90)
    same = {(r["seed"], r["pattern"], r["level_veh_h"]): r["mean_delay_s"] for r in rows if r["arm"] == "max_pressure"}
    second = [r for r in rows if r["arm"] == "second_pressure"]
    out["M"].update(equivalent_within_2s=bool(-2 < out["M"]["interval_s"][0] and out["M"]["interval_s"][1] < 2),
                    identical_runs=sum(same[r["seed"], r["pattern"], r["level_veh_h"]] == r["mean_delay_s"] for r in second),
                    runs=len(second))
    out["G"] = people(rows)
    out["quality"] = quality(rows)
    return out


def people(rows):
    """Lowest person delay under random people-per-vehicle values, overall and by case."""
    arms = ("actuated", "max_pressure", "webster_truth")
    total = np.zeros((9, 3, 5, 2))
    cases = sorted({(r["pattern"], int(r["level_veh_h"])) for r in rows})
    for r in rows:
        if r["arm"] in arms:
            at = cases.index((r["pattern"], int(r["level_veh_h"]))), arms.index(r["arm"])
            total[at] += [[float(r["delay_" + k]), float(r["n_" + k])] for k in CLASSES]
    rng = np.random.default_rng(SEED)
    low, high = np.array([OCCUPANCY[k] for k in CLASSES]).T
    w = rng.uniform(low, high, (10000, 5))
    lost = np.einsum("cak,wk->wca", total[..., 0], w) / np.einsum("cak,wk->wca", total[..., 1], w)
    plain = total[..., 0].sum(axis=2) / total[..., 1].sum(axis=2)
    gap = lost.mean(axis=1)
    surveyed = {}
    for bus in (4, 15, 33):  # JICA 2012, Table 6.2.2 and the bus counts of Table 6.3.3
        v = np.array([1.1, 1.9, 7.8, bus, 1.9])
        d = ((total[..., 0] @ v) / (total[..., 1] @ v)).mean(axis=0)
        surveyed[f"bus_{bus}"] = {a: round(float(x), 3) for a, x in zip(arms, d)}
    return dict(surveyed_people_s=surveyed, vehicle_mean_s={a: round(float(v), 3) for a, v in zip(arms, plain.mean(axis=0))},
                person_mean_range_s={a: [round(float(q), 3) for q in np.quantile(gap[:, i], (0, 0.5, 1))] for i, a in enumerate(arms)},
                overall_leader_share={a: round(float((gap.argmin(axis=1) == i).mean()), 4) for i, a in enumerate(arms)},
                vehicle_leader_by_case=[arms[i] for i in plain.argmin(axis=1)],
                share_of_draws_that_change_the_case_leader=[round(float(v), 4) for v in
                                                           (lost.argmin(axis=2) != plain.argmin(axis=1)).mean(axis=0)])


def mix():
    rows = read(OUT / "mix.csv")
    out = {}
    for share in sorted({r["share"] for r in rows}, key=float):
        part = [r for r in rows if r["share"] == share]
        first = {}
        for r in part:
            first.setdefault((r["pattern"], r["level_veh_h"]), []).append(int(r["seed"]))
        part = [dict(r, unit=int(r["seed"]) - min(first[r["pattern"], r["level_veh_h"]])) for r in part]
        cases, x = panel(part, unit="unit")
        if x["actuated"].shape != (9, 8):
            raise ValueError("mix design")
        out[share] = dict(compare(x["actuated"], x["max_pressure"]), actuated_s=round(float(x["actuated"].mean()), 3),
                          max_pressure_s=round(float(x["max_pressure"].mean()), 3),
                          cases_actuated_lower=int((x["actuated"].mean(1) < x["max_pressure"].mean(1)).sum()))
    return dict(actuated_minus_max_pressure=out, quality=quality([dict(r, arm=f"{r['arm']}_{r['share']}") for r in rows]))


def officer():
    rows = read(OUT / "officer.csv")
    out, primary = {}, {}
    for length in (300, 600, 1200):
        part = [dict(r, arm=r["controller"]) for r in rows if int(r["takeover_s"]) == length]
        _, after = panel(part, lambda r: float(r["extra_queue_after_veh_h"]))
        _, during = panel(part, lambda r: float(r["extra_queue_during_veh_h"]))
        base = [dict(r, arm=r["controller"]) for r in rows if int(r["takeover_s"]) == 0]
        _, none = panel(base)
        _, delay = panel(part)
        primary[f"{length // 60} min"] = compare(after["actuated"], after["max_pressure"])
        out[f"{length // 60} min"] = {}
        for f in ("actuated", "max_pressure"):
            times = [int(r["recovery_s"]) if r["recovery_s"] else math.inf for r in part if r["controller"] == f]
            by_level = {}
            for v in (1500, 2000, 2500):
                t = [int(r["recovery_s"]) if r["recovery_s"] else math.inf for r in part
                     if r["controller"] == f and int(r["level_veh_h"]) == v]
                by_level[v] = None if math.isinf(np.median(t)) else float(np.median(t))
            out[f"{length // 60} min"][f] = dict(
                runs=len(times), never_recovered=sum(math.isinf(t) for t in times),
                recovery_median_s=float(np.median(times)), recovery_90pct_s=float(np.quantile(times, 0.9, method="higher")),
                median_by_level_s=by_level, extra_queue_during_veh_h=round(float(during[f].mean()), 3),
                extra_queue_after_veh_h=round(float(after[f].mean()), 3),
                extra_delay=compare(delay[f], none[f]))
    for t in holm(primary).values():
        t["unit"] = "vehicle hours, named _s by the shared code"
        t.pop("useful")
    text = json.dumps(out).replace("Infinity", "null")
    return dict(primary_actuated_minus_max_pressure=primary, by_length=json.loads(text), quality=quality(rows))


def second_corridor(name="second_confirm.csv"):
    rows = read(OUT / name)
    first = {}
    for r in rows:
        first.setdefault((r["pattern"], r["level_veh_h"]), []).append(int(r["seed"]))
    rows = [dict(r, arm=f"{r['controller']}_{r['tuned']}", unit=int(r["seed"]) - min(first[r["pattern"], r["level_veh_h"]]))
            for r in rows]
    cases, x = panel(rows, unit="unit")
    names = ("fixed_time", "webster", "actuated", "max_pressure")
    return dict(choice=json.loads((OUT / "second_choice.json").read_text()),
                means_s={a: round(float(v.mean()), 3) for a, v in sorted(x.items())},
                primary=compare(x["actuated_local"], x["max_pressure_local"]),
                with_r1_settings=compare(x["actuated_r1"], x["max_pressure_r1"]),
                webster_minus_actuated=compare(x["webster_local"], x["actuated_local"]),
                leader_by_case={f"{p}_{v}": min(names, key=lambda n: x[n + "_local"][i].mean()) for i, (p, v) in enumerate(cases)},
                quality=quality(rows))


def sharing():
    rows = read(OUT / "sharing.csv")
    out = dict(development={o: quality([r for r in rows if r["option"] == o and r["stage"] == "development"], "family")
                            for o in dict.fromkeys(r["option"] for r in rows)})
    full = [r for r in rows if r["stage"] == "nine_cases"]
    if full:
        base = {(r["pattern"], r["level_veh_h"], r["seed"], r["family"]): r for r in read(R3 / "runs_widths.csv")}
        cells = defaultdict(list)
        for r in full:
            b = base[r["pattern"], r["level_veh_h"], r["seed"], r["family"]]
            cells[r["family"], r["pattern"], r["level_veh_h"]].append((float(r["mean_delay_s"]), float(b["mean_delay_s"])))
        out["nine_cases"] = {f: dict(sharing_s=round(float(np.mean([np.mean([a for a, _ in v]) for k, v in cells.items() if k[0] == f])), 3),
                                     lanes_s=round(float(np.mean([np.mean([b for _, b in v]) for k, v in cells.items() if k[0] == f])), 3))
                             for f in ("actuated", "max_pressure", "webster")}
        lead = {}
        for i, name in ((0, "sharing"), (1, "lanes")):
            lead[name] = [min(("actuated", "max_pressure", "webster"), key=lambda f: np.mean([t[i] for t in cells[f, p, v]]))
                          for p, v in sorted({k[1:] for k in cells})]
        out["leaders"] = lead
        out["quality"] = quality(full, "family")
    return out


def wealth(wins):
    """Largest betting wealth after each draw, for a mixture of stakes on both sides."""
    stakes = np.array([s for x in STAKES for s in (x, -x)])
    return np.cumprod(1 + np.asarray(wins, float)[:, None] * stakes, axis=0).mean(axis=1)


def stopping():
    """Question K: false alarms under simulated nulls, and sample sizes on shuffled R2 draws."""
    rng = np.random.default_rng(SEED)
    n, reps = 200, 20000
    signs = rng.choice((-1, 1), (reps, n))
    grow = np.ones((reps, n, 8))
    for j, s in enumerate(x * k for x in STAKES for k in (1, -1)):
        grow[..., j] = np.cumprod(1 + s * signs, axis=1)
    alarm = float((grow.mean(axis=2).max(axis=1) >= 20).mean())
    z = rng.normal(size=(reps, n))
    k = np.arange(1, n + 1)
    mean = np.cumsum(z, axis=1) / k
    sd = np.sqrt(np.maximum(np.cumsum(z ** 2, axis=1) / k - mean ** 2, 1e-12) * k / np.maximum(k - 1, 1))
    naive = float((np.abs(mean / sd * np.sqrt(k))[:, 4:] >= 1.96).any(axis=1).mean())
    found = []
    for tier in ("low", "medium", "high"):
        cells = defaultdict(list)
        for r in read(R2 / f"runs_{tier}.csv"):
            cells[r["arm"], r["pattern"], int(r["level_veh_h"]), int(r["draw"])].append(float(r["mean_delay_s"]))
        for case in sorted({c[1:3] for c in cells}):
            a, b = (np.array([np.mean(cells[f, *case, d]) for d in range(32)]) for f in ("actuated", "max_pressure"))
            stops = []
            for _ in range(1000):
                w = wealth(np.sign(b - a)[rng.permutation(32)])
                hit = np.flatnonzero(w >= 20)
                stops.append(hit[0] + 1 if hit.size else math.inf)
            med = float(np.median(stops))
            found.append(dict(tier=tier, case=f"{case[0]}_{case[1]}", actuated_wins_of_32=int((a < b).sum()),
                              stopped_share=round(float(np.isfinite(stops).mean()), 3),
                              median_draws=None if math.isinf(med) else med))
    return dict(false_alarm_betting=round(alarm, 4), false_alarm_repeated_test=round(naive, 4), draws_in_null=n,
                replay=found, cases_usually_stopped=sum(f["stopped_share"] >= 0.5 for f in found), cases=len(found))


def auc(score, truth):
    order = np.argsort(np.argsort(score, kind="stable"), kind="stable") + 1.0
    pos = truth.sum()
    return float((order[truth].sum() - pos * (pos + 1) / 2) / (pos * (len(truth) - pos)))


def logistic(x, y, penalty=1.0, steps=60):
    """Ridge logistic regression by Newton steps. Columns are already standardised."""
    a = np.column_stack([np.ones(len(x)), x])
    w, ridge = np.zeros(a.shape[1]), penalty * np.eye(a.shape[1])
    ridge[0, 0] = 1e-9
    for _ in range(steps):
        p = 1 / (1 + np.exp(-a @ w))
        w -= np.linalg.solve(a.T @ (a * (p * (1 - p))[:, None]) + ridge, a.T @ (p - y) + ridge @ w)
    return w


def gridlock():
    """Question C on the published R2 runs. Exploratory: these tables have been seen."""
    arms, out = ("actuated", "max_pressure"), {}
    rows_x, rows_y, block, names = [], {a: [] for a in arms}, [], ["volume", "demand distance", "motorcycle share", "north-south pattern", "to-centre pattern", "flow level"]
    choices = defaultdict(list)
    for tier in ("medium", "high"):
        cells = defaultdict(list)
        for r in read(R2 / f"runs_{tier}.csv"):
            if r["arm"] in arms:
                left = (int(r["unfinished"]) + int(r["never_inserted"])) / int(r["cohort"])
                cells[r["pattern"], int(r["level_veh_h"]), int(r["draw"]), r["arm"]].append((float(r["mean_delay_s"]), left >= 0.05))
        for d in read(R2 / f"draws_{tier}.csv"):
            key = d["pattern"], int(d["level_veh_h"]), int(d["draw"])
            rows_x.append([float(d["volume_ratio"]), float(d["js_divergence"]), float(d["mix_motorcycle"]),
                           d["pattern"] == "north_south", d["pattern"] == "to_centre", key[1] / 1000])
            block.append(key[2] >= 16)
            for a in arms:
                rows_y[a].append(any(g for _, g in cells[*key, a]))
        for case in sorted({k[:2] for k in cells}):
            runs = {a: np.array([[t for t in cells[*case, d, a]] for d in range(32)], float) for a in arms}
            rules = dict(mean=lambda z: z[..., 0].mean(), gridlock=lambda z: (z[..., 1].mean(), z[..., 0].mean()),
                         worst=lambda z: np.sort(z[..., 0].ravel())[-4:].mean())
            for train, test in ((slice(0, 16), slice(16, 32)), (slice(16, 32), slice(0, 16))):
                best = {a: runs[a][test][..., 0].mean() for a in arms}
                for name, rule in rules.items():
                    pick = min(arms, key=lambda a: rule(runs[a][train]))
                    z = runs[pick][test]
                    choices[tier, name].append((z[..., 0].mean() - min(best.values()), z[..., 1].mean(), np.sort(z[..., 0].ravel())[-4:].mean()))
    for (tier, name), v in choices.items():
        out.setdefault("rules", {}).setdefault(tier, {})[name] = dict(zip(
            ("regret_in_mean_s", "gridlock_share", "worst_tenth_s"), [round(float(t), 3) for t in np.mean(v, axis=0)]))
    x, block = np.array(rows_x, float), np.array(block)
    x = (x - x.mean(0)) / x.std(0)
    for a in arms:
        y = np.array(rows_y[a])
        folds = []
        for side in (False, True):
            w = logistic(x[block == side], y[block == side])
            folds.append(auc(x[block != side] @ w[1:], y[block != side]))
        volume = [auc(x[block == s][:, 0] * 1.0, y[block == s]) for s in (False, True)]
        out.setdefault("prediction", {})[a] = dict(
            gridlocked_draws=int(y.sum()), draws=len(y), auc_by_block=[round(v, 3) for v in folds],
            auc_volume_only=[round(v, 3) for v in volume],
            coefficients={n: round(float(c), 3) for n, c in zip(names, logistic(x, y)[1:])})
    return out


def analyse():
    out = dict(C=gridlock(), K=stopping())
    for name, file, step in (("evaluation", "evaluation.csv", evaluation), ("H", "mix.csv", mix), ("J", "officer.csv", officer),
                             ("L", "second_confirm.csv", second_corridor), ("N", "sharing.csv", sharing),
                             ("L_lower_demand", "second_lower.csv", lambda: second_corridor("second_lower.csv"))):
        if (OUT / file).exists():
            out[name] = step()
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = json.dumps(analyse(), indent=1) + "\n"
    path = OUT / "summary.json"
    if args.write:
        path.write_text(result, encoding="utf8")
        print(result)
    elif json.loads(path.read_text(encoding="utf8")) != json.loads(result):
        raise ValueError("the committed summary does not match")
    else:
        print("verified")


if __name__ == "__main__":
    main()
