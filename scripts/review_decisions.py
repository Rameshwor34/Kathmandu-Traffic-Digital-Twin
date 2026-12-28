"""Reproduce the manuscript review from committed, paired outputs only.

No simulator required. Do not overwrite the original analysis or decision rules.
"""

import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from math import sqrt
from pathlib import Path

import numpy as np
from joint_information import compare

ROOT = Path(__file__).resolve().parents[1] / "research"
DATA = ROOT / "results/robustness"
OUT = ROOT / "paper/review"
TIERS = ("low", "medium", "high")
ARMS = ("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal")
CASES = [
    (p, n) for p in ("balanced", "north_south", "to_centre") for n in (1500, 2000, 2500)
]


def lower(wins, n):
    z = 1.959963984540054
    p = wins / n
    return (p + z * z / (2 * n) - z * sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / (
        1 + z * z / n
    )


def leadership(costs):
    """Split exact within-draw ties, retain all leaders in a frequency tie."""
    best = costs == costs.min(axis=1, keepdims=True)
    wins = (best / best.sum(axis=1, keepdims=True)).sum(axis=0)
    lead = "|".join(
        ARMS[i]
        for i in np.flatnonzero(np.isclose(wins, wins.max(), rtol=0, atol=1e-10))
    )
    bound = lower(float(wins.max()), len(costs))
    return {
        "leader": lead,
        "wins": float(wins.max()),
        "wilson_lower": round(bound, 6),
        "robust": int(bound >= 0.8),
    }


def worst(loss):
    """Maximum over nine case means, with ties preserved."""
    risk = loss.mean(axis=1).max(axis=0)
    return {
        "minimax": "|".join(
            ARMS[i]
            for i in np.flatnonzero(np.isclose(risk, risk.min(), rtol=0, atol=1e-9))
        ),
        **{arm + "_s": round(float(risk[i]), 5) for i, arm in enumerate(ARMS)},
    }


def stability(cost):
    # dimensions are case, draw, arm, replicate. Keep a reference arm's two
    # replicate choices separate when scoring them on the opposite replicate.
    mean = cost.mean(axis=3)
    regret = mean - mean.min(axis=2, keepdims=True)
    for label, s in (
        ("pooled", slice(None)),
        ("block_1", slice(16)),
        ("block_2", slice(16, None)),
    ):
        yield {"check": label, **worst(regret[:, s, :])}
    split = np.zeros_like(mean)
    for k in (0, 1):
        ref = cost[:, :, :, k].argmin(axis=2, keepdims=True)
        held = cost[:, :, :, 1 - k]
        split += (held - np.take_along_axis(held, ref, axis=2)) / 2
    yield {"check": "opposite_seed", **worst(split)}


def index(rows, tier, ref, allowed):
    table = {}
    for r in rows:
        case = (r["pattern"], int(r["level_veh_h"]))
        d, k = int(r["draw"]), int(r["replicate"])
        key = (case, d, k)
        token = (r["seed"], r["routes_sha256"], r["cohort"])
        if r["tier"] != tier or ref.setdefault(key, token) != token:
            raise ValueError("unpaired runs")
        arm = r["arm"]
        if arm not in allowed or (key, arm) in table:
            raise ValueError("unexpected or duplicate arm")
        if int(r["cohort"]) != sum(
            int(r[x]) for x in ("finished", "unfinished", "never_inserted")
        ):
            raise ValueError("incorrect cohort accounting")
        value = float(r["mean_delay_s"])
        if not np.isfinite(value) or value < 0:
            raise ValueError("bad delay")
        table[key, arm] = round(1000 * value)
    if len(table) != len(allowed) * 576:
        raise ValueError("incomplete roster")
    return table


def cube(table, arms):
    return np.array(
        [
            [
                [[table[(case, d, k), arm] for k in range(2)] for arm in arms]
                for d in range(32)
            ]
            for case in CASES
        ]
    )


def audit():
    inputs = {}

    def read(name):
        path = (DATA / name).resolve()
        data = path.read_bytes().replace(b"\r\n", b"\n")
        inputs[path.relative_to(ROOT).as_posix()] = hashlib.sha256(data).hexdigest()
        return list(csv.DictReader(io.StringIO(data.decode("utf8"))))

    leaders, risks, gaps, quality, weights, holdouts = [], [], [], [], [], []
    for tier in TIERS:
        ref = {}
        base = read(f"r2/runs_{tier}.csv")
        r2 = index(base, tier, ref, (*ARMS, "webster_informed"))
        if len(ref) != 576 or len({v[0] for v in ref.values()}) != 576:
            raise ValueError("duplicate seed")
        all_arms = dict(r2)
        volumes = read(f"r2/draws_{tier}.csv")
        ratios = {
            (r["pattern"], int(r["level_veh_h"]), int(r["draw"])): float(
                r["volume_ratio"]
            )
            for r in volumes
        }
        if len(volumes) != 288 or len(ratios) != 288:
            raise ValueError("invalid demand sample")
        for model, rate in (
            ("mapped", 0),
            ("mapped", 10),
            ("mapped", 20),
            ("imagery", 0),
        ):
            if model == "imagery":
                runs = read(f"r3_regret/runs_{tier}.csv")
                costs = index(runs, tier, ref, ARMS)
            elif rate:
                runs = read(f"r2_missed/runs_{rate}_{tier}.csv")
                changed = index(runs, tier, ref, ("actuated", "max_pressure"))
                costs = r2 | changed
                all_arms.update(
                    {(k, arm + str(rate)): v for (k, arm), v in changed.items()}
                )
            else:
                costs, runs = r2, base
            group = {"network": model, "miss_pct": rate, "tier": tier}
            quality.append(
                {
                    **group,
                    "runs": len(runs),
                    "collision_runs": sum(int(r["collisions"]) > 0 for r in runs),
                    **{
                        k: sum(int(r[k]) for r in runs)
                        for k in (
                            "cohort",
                            "unfinished",
                            "never_inserted",
                            "teleports",
                            "collisions",
                            "signal_violations",
                            "short_all_red",
                        )
                    },
                }
            )
            data = cube(costs, ARMS)
            if model == "imagery":
                maps = np.stack([cube(r2, ARMS), data]).mean(axis=-1) / 1000
                # Match the tie order of the published joint analysis.
                maps = maps[:, :, :, [0, 1, 4, 2, 3]]
                for i, (pattern, n) in enumerate(CASES):
                    volumes = [ratios[pattern, n, d] for d in range(32)]
                    for w in (0.25, 0.5, 0.75):
                        holdouts.append(
                            dict(
                                tier=tier,
                                pattern=pattern,
                                level_veh_h=n,
                                imagery_weight=w,
                                **compare(maps[:, i], volumes, w, 0, hold_block=True),
                            )
                        )
            risks.extend({**group, **row} for row in stability(data / 1000))
            if not rate:
                for (pattern, n), cell in zip(CASES, data, strict=True):
                    delay = cell.sum(axis=2)
                    row = {
                        **group,
                        "pattern": pattern,
                        "level_veh_h": n,
                        **leadership(delay),
                    }
                    for label, block in (("first", delay[:16]), ("second", delay[16:])):
                        row.update(
                            {label + "_" + k: v for k, v in leadership(block).items()}
                        )
                    leaders.append(row)
        extra = read(f"information/runs_{tier}_32.csv")
        expected = {0: {30, 40, 50}, 1: {10, 20, 30}}
        for r in extra:
            loss = int(r["miss_pct"])
            error = int(r["volume_error_pct"])
            if loss:
                if (
                    loss not in expected[0]
                    or error
                    or r["arm"] not in ("actuated", "max_pressure")
                ):
                    raise ValueError("bad detector arm")
                r["arm"] += str(loss)
            else:
                if abs(error) not in expected[1] or r["arm"] != "webster_forecast":
                    raise ValueError("bad forecast arm")
                r["arm"] += str(abs(error))
        tags = tuple(
            x + str(q) for q in (30, 40, 50) for x in ("actuated", "max_pressure")
        ) + tuple("webster_forecast" + str(e) for e in (10, 20, 30))
        values = all_arms | index(extra, tier, ref, tags)
        samples = np.array(
            [
                int(ref[case, d, k][2])
                for case in CASES
                for d in range(32)
                for k in range(2)
            ]
        )
        for err in (0, 10, 20, 30):
            for q in (0, 10, 20, 30, 40, 50):
                arms = (
                    "webster_forecast" + str(err) if err else "webster_informed",
                    "actuated" + str(q) if q else "actuated",
                )
                pairs = cube(values, arms)
                delta = (pairs[:, :, 0, :] - pairs[:, :, 1, :]).ravel() / 1000
                weights.append(
                    {
                        "tier": tier,
                        "forecast_error_pct": err,
                        "miss_pct": q,
                        "pairs": len(delta),
                        "cohort": int(samples.sum()),
                        "run_mean_gap_s": round(float(delta.mean()), 6),
                        "cohort_weighted_gap_s": round(
                            float(np.average(delta, weights=samples)), 6
                        ),
                        "timing_lower_pairs": int((delta < 0).sum()),
                        "timing_lower_cases": int(
                            (delta.reshape(9, -1).mean(axis=1) < 0).sum()
                        ),
                    }
                )
        means = (
            cube(
                values,
                (
                    "webster_informed",
                    "webster_forecast10",
                    "webster_forecast20",
                    "webster_forecast30",
                    "actuated",
                    "actuated30",
                ),
            ).mean(axis=(1, 3))
            / 1000
        )
        for (pattern, n), v in zip(CASES, means, strict=True):
            gaps.append(
                dict(
                    tier=tier,
                    pattern=pattern,
                    level_veh_h=n,
                    **{
                        f"gap_vs_restored_error_{e}_s": round(float(v[j] - v[4]), 6)
                        for j, e in enumerate((0, 10, 20, 30))
                    },
                    gap_at_30_missed_zero_error_s=round(float(v[0] - v[5]), 6),
                )
            )

    gate = read("information/gate_confirm.csv")
    refs = {
        r["seed"]: r
        for r in read("r2/runs_medium.csv")
        if r["level_veh_h"] == "2500"
        and r["arm"] == "max_pressure"
        and int(r["draw"]) >= 5
    }
    before = []
    for r in gate:
        b = refs.pop(r["seed"])
        if (
            any(b[k] != r[k] for k in ("pattern", "draw", "routes_sha256", "cohort"))
            or b["mean_delay_s"] != r["baseline_s"]
        ):
            raise ValueError("gate reference changed")
        before.append(b)
    if refs or len(before) != 162:
        raise ValueError("gate row missing")
    completion = []
    for name, rows in (("untreated", before), ("limited", gate)):
        totals = {
            k: sum(int(r[k]) for r in rows)
            for k in ("cohort", "unfinished", "never_inserted")
        }
        completion.append(
            dict(
                arm=name,
                **totals,
                incomplete=totals["unfinished"] + totals["never_inserted"],
                weighted_delay_s=round(
                    sum(int(r["cohort"]) * float(r["mean_delay_s"]) for r in rows)
                    / totals["cohort"],
                    6,
                ),
            )
        )
    confirmations = read("r1/confirmation.csv")
    primary = read("r1/primary.csv")
    for test in primary:
        groups = defaultdict(dict)
        for r in confirmations:
            if "global" in r["rules"].split("+") and all(
                r[k] == test[k] for k in ("pattern", "level_veh_h")
            ):
                groups[r["seed"]][r["family"]] = r
        if len(groups) != 20:
            raise ValueError("missing confirmation data")
        diffs = []
        for pair in groups.values():
            x, y = pair["actuated"], pair["max_pressure"]
            if x["routes_sha256"] != y["routes_sha256"]:
                raise ValueError("unmatched confirmation")
            diffs.append(float(x["mean_delay_s"]) - float(y["mean_delay_s"]))
        if abs(np.mean(diffs) - float(test["mean"])) > 0.00051 or sum(
            d < 0 for d in diffs
        ) != int(test["first_lower_seeds"]):
            raise ValueError("R1 contrast changed")
    results = {
        "leaders": leaders,
        "risk": risks,
        "gaps": gaps,
        "quality": quality,
        "completion": completion,
        "confirmation": primary,
        "weighting": weights,
    }
    results["block_value"] = holdouts
    measured = read("../../evidence/kathmandu_saturation_flow.csv")
    approaches = read("../../evidence/capacity_check.csv")
    width = np.array([float(x["width_m"]) for x in measured])
    flow = np.array([float(x["saturation_flow_pcu_h"]) for x in measured])
    slope = float(width @ flow / (width @ width))
    discharge = next(
        float(x["saturation_flow_veh_h"])
        for x in read("r3/discharge.csv")
        if x["fleet"] == "mix"
    )
    fleet = np.array(
        [0.45, 0.25, 0.10, 0.10, 0.10]
    )  # motorcycle, passenger car, tempo, bus, truck
    capacities = []
    for conversion, pcu in (
        ("original", [0.25, 1, 1.3, 2.19, 2.65]),
        ("JICA_proxies", [0.3, 1, 1, 3, 1.5]),
    ):
        lane = discharge * float(fleet @ pcu)
        for intercept, coefficient in ((0, slope), (143.769, 506.247)):
            ratios = [
                int(x["lanes"]) * lane / (intercept + coefficient * float(x["width_m"]))
                for x in approaches
            ]
            if (
                conversion == "original"
                and not intercept
                and any(
                    round(v, 2) != float(r["model_over_law"])
                    for v, r in zip(ratios, approaches, strict=True)
                )
            ):
                raise ValueError("original capacity comparison changed")
            capacities.append(
                {
                    "conversion": conversion,
                    "intercept": intercept,
                    "slope": round(coefficient, 6),
                    "lane_pcu_h": round(lane, 3),
                    "min_ratio": round(min(ratios), 6),
                    "max_ratio": round(max(ratios), 6),
                    "above_1_5": sum(r > 1.5 for r in ratios),
                }
            )
    results["capacity"] = capacities
    return inputs, results


def generate(write=False):
    inputs, results = audit()

    def check(name, content):
        path = OUT / name
        if write:
            OUT.mkdir(exist_ok=True)
            path.write_text(content, encoding="utf8", newline="\n")
        elif path.read_text(encoding="utf8") != content:
            raise ValueError("stale review record " + name)

    for name, rows in results.items():
        f = io.StringIO()
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        check(name + ".csv", f.getvalue())
    check("sources.json", json.dumps(inputs, sort_keys=True, indent=2) + "\n")
    print(
        len(inputs), "sources checked,", sum(map(len, results.values())), "review rows"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    generate(parser.parse_args().write)
