"""Value of a lane-model label and noisy volume band for family selection.

Use the matched, complete-detection R2 and R3m tables. Each network retains
its own tuning. This is an analysis of family choice, not of physical surveys.
"""

import argparse
from statistics import fmean

import numpy as np
from analyse_information import (
    ARMS,
    ERRORS,
    OUT,
    ROOT,
    information,
    read,
    register,
    save,
)


def heldout(costs, weights, channel, folds):
    """Fit on other draws. Use their pooled choice for unseen observations."""
    gain = 0.0
    for fold in np.unique(folds):
        test = folds == fold
        train = ~test
        weighted = costs[train] * weights[train, None]
        default = weighted.sum(axis=0).argmin()
        choices = (channel[train].T @ weighted).argmin(axis=1)
        choices[channel[train].T @ weights[train] == 0] = default
        value = (channel[test] * costs[test][:, choices]).sum(axis=1)
        gain += weights[test] @ (costs[test, default] - value)
    return float(gain)


def compare(costs, ratios, prior, error, *, hold_block=False):
    """Layout is [original, imagery] x draw x family. Integrate both error signs."""
    costs = np.asarray(costs, dtype=float)
    ratios = np.asarray(ratios, dtype=float)
    n = len(ratios)
    if (
        n < 4
        or n % 4
        or ratios.shape != (n,)
        or costs.ndim != 3
        or costs.shape[:2] != (2, n)
        or not np.isfinite(ratios).all()
        or (ratios <= 0).any()
        or not 0 <= prior <= 1
        or not 0 <= error < 100
    ):
        raise ValueError("invalid matched design")
    matrix = costs.reshape(2 * n, -1)
    weights = np.repeat([1 - prior, prior], n) / n
    folds = np.tile(np.arange(n) // (n // 2) if hold_block else np.arange(n) % 4, 2)
    reported = ratios[:, None] * (1 + np.array([-1, 1]) * error / 100)
    band = np.tile(np.eye(3)[np.digitize(reported, [0.9, 1.1])].mean(axis=1), (2, 1))
    lane = np.repeat(np.eye(2), n, axis=0)
    both = (lane[:, :, None] * band[:, None, :]).reshape(2 * n, 6)
    out = {}
    for name, channel in (("lane", lane), ("band", band), ("both", both)):
        out[name + "_evsi_s"] = round(information(matrix, weights, channel), 6)
        out[name + "_holdout_s"] = round(heldout(matrix, weights, channel, folds), 6)
    return out


def analyse(tier):
    db, ref = {}, {}
    for source, prefix in (("r2", ""), ("r3_regret", "sat_")):
        rows = read(ROOT / source / f"runs_{tier}.csv")
        for row in rows:
            if row["arm"] in ARMS:
                register(db, row, prefix + row["arm"], ref)
    ratios = {}
    for r in read(ROOT / "r2" / f"draws_{tier}.csv"):
        k = r["pattern"], int(r["level_veh_h"]), int(r["draw"])
        if k in ratios or r["tier"] != tier:
            raise ValueError("invalid volume row")
        ratios[k] = float(r["volume_ratio"])
    cases = sorted({k[:2] for k in ref})
    expected = {(*case, d, r) for case in cases for d in range(32) for r in range(2)}
    if (
        len(cases) != 9
        or set(ref) != expected
        or len(db) != 5760
        or set(ratios) != {k[:3] for k in ref}
        or any(v[0] != tier for v in ref.values())
    ):
        raise ValueError("incomplete two-map comparison")
    for case in cases:
        costs = np.array(
            [
                [
                    [
                        fmean(db[(*case, d, r), prefix + arm] for r in range(2))
                        for arm in ARMS
                    ]
                    for d in range(32)
                ]
                for prefix in ("", "sat_")
            ]
        )
        volumes = [ratios[*case, d] for d in range(32)]
        for prior in (0.25, 0.5, 0.75):
            for error in ERRORS:
                yield dict(
                    tier=tier,
                    pattern=case[0],
                    level_veh_h=case[1],
                    imagery_weight=prior,
                    error_pct=error,
                    **compare(costs, volumes, prior, error),
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows = [r for tier in ("low", "medium", "high") for r in analyse(tier)]
    path = OUT / "joint.csv"
    if args.check:
        if read(path) != [{k: str(v) for k, v in r.items()} for r in rows]:
            raise ValueError("joint results changed")
    else:
        save(path, rows)
    print("imagery_weight error_pct", *(k for k in rows[0] if k.endswith("_s")))
    for w in (0.25, 0.5, 0.75):
        for e in ERRORS:
            sample = [
                r for r in rows if r["imagery_weight"] == w and r["error_pct"] == e
            ]
            print(
                w,
                e,
                *(
                    round(fmean(r[k] for r in sample), 4)
                    for k in sample[0]
                    if k.endswith("_s")
                ),
            )
