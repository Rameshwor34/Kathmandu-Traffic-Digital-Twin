"""Small-sample paired inference for the S8 corridor study."""
from collections import defaultdict
from itertools import combinations
from math import sqrt

import numpy as np

from traffic_twin.study import METRICS, SEEDS


def signed_rank(differences):
    """Two-sided exact sign randomization, conditional on nonzero magnitudes."""
    ordered = sorted((abs(d), d > 0) for d in differences if d)
    # Double midranks to make all subset sums integers, even with ties.
    ranks = []
    positive = 0
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and ordered[end][0] == ordered[start][0]:
            end += 1
        rank = start + 1 + end
        ranks.extend([rank] * (end - start))
        positive += rank * sum(sign for _, sign in ordered[start:end])
        start = end
    total = sum(ranks)
    counts = [1] + [0] * total
    for rank in ranks:
        for i in range(total, rank - 1, -1):
            counts[i] += counts[i - rank]
    tail = min(positive, total - positive)
    return min(1.0, 2 * sum(counts[:tail + 1]) / 2 ** len(ranks))


def holm(values):
    adjusted = [0.0] * len(values)
    floor = 0.0
    for position, i in enumerate(sorted(range(len(values)), key=values.__getitem__)):
        floor = max(floor, min(1.0, (len(values) - position) * values[i]))
        adjusted[i] = floor
    return adjusted


def tau_b(first, second):
    """Kendall tau-b on aligned vectors. Constant orderings are undefined."""
    score = nx = ny = 0
    for (a, b), (c, d) in combinations(zip(first, second, strict=True), 2):
        nx += int(a != c)
        ny += int(b != d)
        score += int((a - c) * (b - d) > 0) - int((a - c) * (b - d) < 0)
    return score / sqrt(nx * ny) if nx and ny else None


def estimate(values, samples):
    low, high = np.percentile(samples, [2.5, 97.5])
    return dict(mean=round(float(values.mean()), 6), low=round(float(low), 6),
                high=round(float(high), 6))


def analyse(rows):
    """Input has passed study.validate_rows. SUMO outcomes have 0.001 precision."""
    cells = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        key = (row["pattern"], int(row["level_veh_h"]))
        cells[key][row["controller"]][int(row["seed"])] = row
    rng = np.random.default_rng(802)
    indices = rng.integers(len(SEEDS), size=(10000, len(SEEDS)))
    summaries, tests, stability, diagnostics = [], [], [], []
    orders = {}
    for (pattern, level), data in sorted(cells.items()):
        condition = dict(pattern=pattern, level_veh_h=level)
        names = sorted(data)
        growing = {}
        for name in names:
            batch = list(data[name].values())
            growing[name] = sum(float(r["load_growth"]) > 1.25 for r in batch)
            diagnostics.append(dict(**condition, controller=name, growing_seeds=growing[name],
                                    **{k: sum(int(r[k]) for r in batch) for k in (
                                        "teleports", "collisions", "unfinished", "never_inserted",
                                        "signal_violations", "short_all_red", "cohort")}))
        family = []
        for metric in METRICS:
            values = np.array([[float(data[name][s][metric]) for s in SEEDS] for name in names])
            units = np.rint(values * 1000).astype(np.int64)
            totals = units.sum(axis=1)
            if metric == "mean_delay_s":
                orders[pattern, level] = totals.tolist()
            samples = values[:, indices].mean(axis=2)
            for i, name in enumerate(names):
                rank = 1 + int(np.sum(totals > totals[i] if metric == "throughput_veh_h"
                                      else totals < totals[i]))
                summaries.append(dict(**condition, metric=metric, controller=name,
                                      **estimate(values[i], samples[i]), rank=rank,
                                      growing_seeds=growing[name]))
            for i, j in combinations(range(len(names)), 2):
                delta = units[i] - units[j]
                family.append(dict(**condition, metric=metric, first=names[i], second=names[j],
                                   **estimate(values[i] - values[j], samples[i] - samples[j]),
                                   nonzero=int(np.count_nonzero(delta)), p=signed_rank(delta.tolist()),
                                   growing=bool(growing[names[i]] or growing[names[j]])))
        for test, adjusted in zip(family, holm([t["p"] for t in family])):
            tests.append(dict(**test, p_holm=adjusted))
    for a, b in combinations(orders, 2):
        stability.append(dict(pattern_a=a[0], level_a=a[1], pattern_b=b[0], level_b=b[1],
                              tau_b=tau_b(orders[a], orders[b])))
    return dict(summary=summaries, comparisons=tests, stability=stability, diagnostics=diagnostics)
