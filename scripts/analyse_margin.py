"""Recompute the planning-margin result from the committed runs. See margin/plan.md.

Needs numpy. Without options it checks the committed summary, with --write it replaces it.
"""
import argparse
import json
from collections import defaultdict

import numpy as np

from margin_model import GRID, OUT, TESTS, choose, curve, error_model, expected, read

BOOT, FLIPS, SEED = 10000, 100000, 270301


def panel(rows, arms):
    """Delay by case, draw, replicate and arm, after checking that arms share their schedule."""
    cases = sorted({(r["pattern"], int(r["level_veh_h"])) for r in rows})
    draws = 1 + max(int(r["draw"]) for r in rows)
    shape = (len(cases), draws, 2, len(arms))
    delay, open_trips, cohort = (np.full(shape, np.nan) for _ in range(3))
    routes = defaultdict(set)
    for r in rows:
        at = (cases.index((r["pattern"], int(r["level_veh_h"]))), int(r["draw"]),
              int(r["replicate"]), arms.index(r["arm"]))
        if not np.isnan(delay[at]):
            raise ValueError(f"repeated run {at}")
        n, done = int(r["cohort"]), int(r["finished"])
        if done + int(r["unfinished"]) + int(r["never_inserted"]) != n:
            raise ValueError(f"lost vehicles {at}")
        delay[at], open_trips[at], cohort[at] = float(r["mean_delay_s"]), n - done, n
        routes[at[:3]].add((r["routes_sha256"], n))
    if np.isnan(delay).any() or any(len(v) != 1 for v in routes.values()):
        raise ValueError("incomplete or unpaired runs")
    return cases, delay, open_trips, cohort


def compare(delay, open_trips, cohort, arms, first, second):
    i, j = arms.index(first), arms.index(second)
    by_run = delay[..., i] - delay[..., j]
    by_draw = by_run.mean(axis=2)
    rng = np.random.default_rng(SEED)
    c, d = by_draw.shape
    picks = rng.integers(0, d, (BOOT, c, d))
    boot = np.take_along_axis(by_draw[None], picks, axis=2).mean(axis=(1, 2))
    signs = rng.choice((-1.0, 1.0), (FLIPS, c * d))
    flips = np.abs(signs @ by_draw.ravel()) / by_draw.size
    share = open_trips / cohort * 300
    return dict(first=first, second=second, mean_s=round(float(by_draw.mean()), 3),
                ci95_s=[round(float(x), 3) for x in np.quantile(boot, (0.025, 0.975))],
                sign_flip_p=round(float((1 + (flips >= abs(by_draw.mean()) - 1e-12).sum())
                                        / (1 + FLIPS)), 5),
                draws_first_lower=int((by_draw < 0).sum()), draws=by_draw.size,
                median_s=round(float(np.median(by_draw)), 3),
                open_trip_range_300s=[round(float((by_run - share[..., j]).mean()), 3),
                                      round(float((by_run + share[..., i]).mean()), 3)],
                by_case_s=[round(float(x), 3) for x in by_draw.mean(axis=1)],
                by_block_s=[round(float(x), 3) for x in
                            (by_draw[:, :d // 2].mean(), by_draw[:, d // 2:].mean())])


def quality(rows):
    """Traffic that never finished and simulator events, by arm."""
    keys = ("cohort", "unfinished", "never_inserted", "teleports", "collisions",
            "signal_violations", "short_all_red")
    total = defaultdict(lambda: dict.fromkeys(keys, 0))
    for r in rows:
        for k in keys:
            total[r["arm"]][k] += int(r[k])
    return dict(total)


def analyse():
    dev = read("development.csv")
    arms = [f"k{k:g}" for k in GRID]
    cases, delay, left, size = panel(dev, arms)
    if delay.shape != (9, 8, 2, 14):
        raise ValueError("development design")
    values = curve(dev)
    if not np.allclose(values, delay.mean(axis=(0, 1, 2)), atol=1e-9):
        raise ValueError("the two curve calculations disagree")
    sizes = {"half": 0.5, "measured": 1, "double": 2, "four times": 4}
    spread = error_model()["common_sd"]
    fine = [round(1 + 0.05 * i, 2) for i in range(31)]
    out = dict(
        cases=[list(c) for c in cases], curve_s={a: round(v, 3) for a, v in zip(arms, values)},
        case_best={f"{p}_{v}": arms[int(i)] for (p, v), i in
                   zip(cases, delay.mean(axis=(1, 2)).argmin(axis=1))},
        block_best=[arms[int(delay[:, s].mean(axis=(0, 1, 2)).argmin())]
                    for s in (slice(0, 4), slice(4, 8))],
        best_factor_by_shared_error={
            name: dict(sd=round(spread * f, 4), factor=min(fine, key=lambda m: expected(
                values, m, spread * f))) for name, f in sizes.items()},
        development_quality=quality(dev))
    if (OUT / "confirmation.csv").exists():
        rows = read("confirmation.csv")
        _, delay, left, size = panel(rows, list(TESTS))
        if delay.shape != (9, 16, 2, 6):
            raise ValueError("confirmation design")
        out["arm_means_s"] = {a: round(float(x), 3) for a, x in
                              zip(TESTS, delay.mean(axis=(0, 1, 2)))}
        out["tests"] = [compare(delay, left, size, list(TESTS), a, b) for a, b in (
            ("count_xm", "count_x1"), ("true_xm", "true_x1"), ("count_x1", "true_x1"),
            ("count_ceiling", "count_xm"), ("count_ceiling", "count_x1"),
            ("count_xm", "actuated"))]
        out["confirmation_quality"] = quality(rows)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    made = (OUT / "choice.json").read_text()
    choose()
    if (OUT / "choice.json").read_text() != made:
        raise ValueError("the committed choice does not follow from the development runs")
    result = json.dumps(analyse(), indent=1) + "\n"
    path = OUT / "summary.json"
    if args.write:
        path.write_text(result)
    elif path.read_text() != result:
        raise ValueError("the committed summary does not match")
    print(result if args.write else "verified")


if __name__ == "__main__":
    main()
