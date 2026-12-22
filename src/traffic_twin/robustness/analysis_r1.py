"""R1 analysis: response curves, sign reversals and paired confirmation tests.

Tables come only from development.csv, confirmation.csv, selection.json and the
published S8 comparisons, so they can be rebuilt without SUMO.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from statistics import fmean
from typing import Any, Mapping, Sequence

import numpy as np

from traffic_twin.study_stats import holm, signed_rank, tau_b

RESAMPLES = 10000
BOOTSTRAP_SEED = 511
RULES = ("s8", "global", "per_cell")
PRIMARY = ("actuated", "max_pressure")
PRIMARY_LEVELS = (2500, 3000)
ALPHA = 0.05
Row = Mapping[str, Any]


def units(value: Any) -> int:
    """Delay in whole milliseconds. SUMO metrics are stored with three decimals."""
    return round(float(value) * 1000)


def interval(values: np.ndarray, indices: np.ndarray) -> dict[str, float]:
    low, high = np.percentile(values[indices].mean(axis=1), [2.5, 97.5])
    return dict(mean=round(float(values.mean()), 3), low=round(float(low), 3),
                high=round(float(high), 3))


def curves(rows: Sequence[Row]) -> list[dict[str, Any]]:
    """Mean development delay of every setting, overall and in each cell."""
    groups: dict[str, list[Row]] = {}
    for row in rows:
        groups.setdefault(row["setting"], []).append(row)
    table = []
    for setting, batch in groups.items():
        cells: dict[str, list[float]] = defaultdict(list)
        for r in batch:
            cells[f"{r['pattern']}_{int(r['level_veh_h'])}"].append(float(r["mean_delay_s"]))
        table.append(dict(
            family=batch[0]["family"], setting=setting, runs=len(batch),
            mean_delay_s=round(fmean(float(r["mean_delay_s"]) for r in batch), 3),
            growing_runs=sum(float(r["load_growth"]) > 1.25 for r in batch),
            teleports=sum(int(r["teleports"]) for r in batch),
            **{k: round(fmean(v), 3) for k, v in sorted(cells.items())}))
    return table


def reversals(rows: Sequence[Row], initial: Mapping[str, set[str]]) -> list[dict[str, Any]]:
    """Share of setting pairs in which the first family has the lower mean delay.

    Only the initial grids count, so an extension cannot change the map.
    """
    totals: dict[tuple, int] = defaultdict(int)
    for r in rows:
        if r["setting"] in initial[r["family"]]:
            totals[r["pattern"], int(r["level_veh_h"]), r["family"], r["setting"]] += units(
                r["mean_delay_s"])
    cells: dict[tuple, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for (pattern, level, family, _), total in totals.items():
        cells[pattern, level][family].append(total)
    table = []
    for (pattern, level), data in sorted(cells.items()):
        for a, b in combinations(sorted(data), 2):
            pairs = [(x, y) for x in data[a] for y in data[b]]
            share = sum((x < y) + 0.5 * (x == y) for x, y in pairs) / len(pairs)
            table.append(dict(pattern=pattern, level_veh_h=level, first=a, second=b,
                              setting_pairs=len(pairs), first_lower_share=round(share, 4),
                              reversal_share=round(min(share, 1 - share), 4)))
    return table


def by_rule(rows: Sequence[Row]) -> dict[str, dict[tuple, dict[str, dict[int, Row]]]]:
    """rule -> (pattern, level) -> family -> seed -> row."""
    data: dict = {r: defaultdict(lambda: defaultdict(dict)) for r in RULES}
    for row in rows:
        for rule in row["rules"].split("+"):
            slot = data[rule][row["pattern"], int(row["level_veh_h"])][row["family"]]
            if int(row["seed"]) in slot:
                raise ValueError(f"two runs for {rule} {row['setting']} {row['demand']}")
            slot[int(row["seed"])] = row
    return data


def s8_sign(comparisons: Sequence[Row], pattern: str, level: int) -> int:
    match = [c for c in comparisons if (c["pattern"], int(c["level_veh_h"]), c["metric"]) ==
             (pattern, level, "mean_delay_s") and {c["first"], c["second"]} == set(PRIMARY)]
    if len(match) != 1:
        raise ValueError(f"no unique S8 comparison for {pattern} {level}")
    sign = 1 if float(match[0]["mean"]) > 0 else -1
    return sign if match[0]["first"] == PRIMARY[0] else -sign


def confirm(rows: Sequence[Row], comparisons: Sequence[Row], seeds: Sequence[int],
            ) -> dict[str, list[dict[str, Any]]]:
    data = by_rule(rows)
    indices = np.random.default_rng(BOOTSTRAP_SEED).integers(
        len(seeds), size=(RESAMPLES, len(seeds)))

    def series(rule: str, cell: tuple, family: str) -> np.ndarray:
        runs = data[rule][cell][family]
        if set(runs) != set(seeds):
            raise ValueError(f"incomplete seeds for {rule} {cell} {family}")
        return np.array([units(runs[s]["mean_delay_s"]) for s in seeds], dtype=np.int64)

    summary, stability, gains, orders = [], [], [], {}
    for rule in RULES:
        for cell in sorted(data[rule]):
            families = sorted(data[rule][cell])
            values = {f: series(rule, cell, f) for f in families}
            totals = {f: int(v.sum()) for f, v in values.items()}
            orders[rule, cell] = [totals[f] for f in families]
            for f in families:
                runs = data[rule][cell][f].values()
                summary.append(dict(
                    rule=rule, pattern=cell[0], level_veh_h=cell[1], family=f,
                    setting=next(iter(runs))["setting"], **interval(values[f] / 1000, indices),
                    rank=1 + sum(t < totals[f] for t in totals.values()),
                    growing_seeds=sum(float(r["load_growth"]) > 1.25 for r in runs),
                    **{k: sum(int(r[k]) for r in runs) for k in (
                        "teleports", "collisions", "unfinished", "never_inserted", "cohort")}))
        for a, b in combinations(sorted(data[rule]), 2):
            stability.append(dict(rule=rule, pattern_a=a[0], level_a=a[1], pattern_b=b[0],
                                  level_b=b[1], tau_b=tau_b(orders[rule, a], orders[rule, b])))
    for cell in sorted(data["global"]):
        families = sorted(data["global"][cell])
        means = sorted(series("global", cell, f).mean() / 1000 for f in families)
        for f in families:
            gain = (series("s8", cell, f) - series("global", cell, f)) / 1000
            gains.append(dict(pattern=cell[0], level_veh_h=cell[1], family=f,
                              **{f"gain_{k}": v for k, v in interval(gain, indices).items()},
                              best_to_second_gap=round(float(means[1] - means[0]), 3),
                              tau_b_s8_vs_global=tau_b(orders["s8", cell], orders["global", cell])))

    primary = []
    for pattern in sorted({c[0] for c in data["global"]}):
        for level in PRIMARY_LEVELS:
            cell = (pattern, level)
            delta = series("global", cell, PRIMARY[0]) - series("global", cell, PRIMARY[1])
            growing = any(float(r["load_growth"]) > 1.25 for f in PRIMARY
                          for r in data["global"][cell][f].values())
            primary.append(dict(pattern=pattern, level_veh_h=level, first=PRIMARY[0],
                                second=PRIMARY[1], **interval(delta / 1000, indices),
                                first_lower_seeds=int((delta < 0).sum()), seeds=len(seeds),
                                p=signed_rank(delta.tolist()), growing=growing,
                                s8_sign=s8_sign(comparisons, pattern, level)))
    for test, adjusted in zip(primary, holm([t["p"] for t in primary])):
        test["p_holm"] = adjusted
        same = (test["mean"] > 0) == (test["s8_sign"] > 0)
        test["outcome"] = ("unresolved" if adjusted >= ALPHA else
                           "H1a order survives" if same else "H1b order reversed")
    return dict(summary=summary, stability=stability, gains=gains, primary=primary)


__all__ = ["confirm", "curves", "reversals"]
