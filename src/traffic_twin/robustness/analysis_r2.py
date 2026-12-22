"""R2 analysis. Demand draws are the independent units and keep both of their seeds."""

from __future__ import annotations

from itertools import combinations
from math import sqrt
from typing import Any, Mapping, Sequence

import numpy as np

from traffic_twin.study_stats import tau_b

COMMON = ("fixed_time", "coordinated", "actuated", "max_pressure")
SETS = {"primary": (*COMMON, "webster_nominal"), "informed": (*COMMON, "webster_informed")}
ARMS = (*COMMON, "webster_nominal", "webster_informed")
RESAMPLES, BOOTSTRAP_SEED, ROBUST = 10000, 602, 0.80


def wilson_low(p: float, n: int, z: float = 1.959963984540054) -> float:
    return (p + z * z / 2 / n - z * sqrt(p * (1 - p) / n + z * z / 4 / n / n)) / (1 + z * z / n)


def best_share(delay: np.ndarray) -> np.ndarray:
    """1 for the lowest delay of each draw, split equally over exact ties."""
    hit = delay == delay.min(axis=1, keepdims=True)
    return hit / hit.sum(axis=1, keepdims=True)


def regret(delay: np.ndarray) -> np.ndarray:
    return delay - delay.min(axis=1, keepdims=True)


def split_regret(cube: np.ndarray) -> np.ndarray:
    """Best arm chosen on one seed and scored on the other, averaged both ways."""
    draws = np.arange(len(cube))
    parts = [cube[:, :, 1 - k] - cube[draws, cube[:, :, k].argmin(axis=1), 1 - k][:, None] for k in (0, 1)]
    return (parts[0] + parts[1]) / 2


def components(values: np.ndarray) -> tuple[float, float]:
    """Between-draw and between-seed variance of a draw by seed table (nested ANOVA)."""
    k = values.shape[1]
    within = float(values.var(axis=1, ddof=1).mean())
    between = float(k * values.mean(axis=1).var(ddof=1))
    return max(0.0, (between - within) / k), within


def spearman(x: np.ndarray, y: np.ndarray) -> float | None:
    def ranks(v: np.ndarray) -> np.ndarray:
        return np.array([(v < a).sum() + ((v == a).sum() + 1) / 2 for a in v])
    a, b = ranks(x), ranks(y)
    return None if a.std() == 0 or b.std() == 0 else float(np.corrcoef(a, b)[0, 1])


def analyse(rows: Sequence[Mapping[str, Any]], draws: Sequence[Mapping[str, Any]],
            nominal: Mapping[tuple[str, int], Mapping[str, float]], count: int,
            ) -> dict[str, list[dict[str, Any]]]:
    """``nominal`` holds the R1 retuned mean delay by (pattern, level) and family."""
    index: dict[tuple, float] = {}
    for r in rows:
        key = (r["tier"], r["pattern"], int(r["level_veh_h"]), int(r["draw"]), r["arm"], int(r["replicate"]))
        if key in index:
            raise ValueError(f"duplicate run {key}")
        index[key] = round(float(r["mean_delay_s"]) * 1000)
    info = {(d["tier"], d["pattern"], int(d["level_veh_h"]), int(d["draw"])): d for d in draws}
    picks = np.random.default_rng(BOOTSTRAP_SEED).integers(count, size=(RESAMPLES, count))

    def ci(v: np.ndarray, name: str) -> dict[str, float]:
        low, high = np.percentile(v[picks].mean(axis=1), [2.5, 97.5])
        return {name: round(float(v.mean()), 4), f"{name}_low": round(float(low), 4),
                f"{name}_high": round(float(high), 4)}

    out: dict[str, list] = {k: [] for k in ("leaders", "arms", "pairs", "information", "variance",
                                            "distance")}
    for case in sorted({k[:3] for k in index}):
        head = dict(zip(("tier", "pattern", "level_veh_h"), case))
        try:
            cube = np.array([[[index[(*case, d, a, s)] for s in (0, 1)] for a in ARMS]
                             for d in range(count)], dtype=float) / 1000
        except KeyError as exc:
            raise ValueError(f"missing run {exc}") from None
        delay = cube.mean(axis=2)
        order = nominal[case[1], case[2]]
        for label, names in SETS.items():
            cols = [ARMS.index(a) for a in names]
            sub, sub_cube = delay[:, cols], cube[:, cols]
            share, lost, honest = best_share(sub), regret(sub), split_regret(sub_cube)
            p = share.mean(axis=0)
            lead = int(p.argmax())
            half = count // 2
            halves = [best_share(x).mean(axis=0) for x in (sub[:half], sub[half:])]
            taus = [tau_b(list(x), [order[a.split("_")[0] if "webster" in a else a] for a in names])
                    for x in sub]
            out["leaders"].append(dict(
                **head, choice_set=label, leader=names[lead], p_best=round(float(p[lead]), 4),
                wilson_low=round(wilson_low(float(p[lead]), count), 4),
                robust="yes" if wilson_low(float(p[lead]), count) >= ROBUST else "no",
                regret_mean_s=round(float(lost[:, lead].mean()), 3),
                regret_p90_s=round(float(np.percentile(lost[:, lead], 90)), 3),
                mean_tau_b_to_nominal=round(float(np.mean(taus)), 4),
                draws_with_nominal_order=sum(t == 1 for t in taus),
                first_half_leader=names[int(halves[0].argmax())],
                second_half_leader=names[int(halves[1].argmax())]))
            for i, a in enumerate(names):
                out["arms"].append(dict(
                    **head, choice_set=label, arm=a, **ci(share[:, i], "p_best"),
                    **ci(lost[:, i], "regret_s"),
                    regret_p90_s=round(float(np.percentile(lost[:, i], 90)), 3),
                    split_seed_regret_s=round(float(honest[:, i].mean()), 3),
                    regret_first_half_s=round(float(lost[:half, i].mean()), 3),
                    regret_second_half_s=round(float(lost[half:, i].mean()), 3)))
        for i, a in enumerate(ARMS):
            d, s = components(cube[:, i])
            out["variance"].append(dict(**head, quantity=a, draw_variance=round(d, 3),
                                        seed_variance=round(s, 3),
                                        draw_share=round(d / (d + s), 4) if d + s else None))
        for i, j in combinations(range(len(ARMS)), 2):
            gap = delay[:, i] - delay[:, j]
            win = (gap < 0) + 0.5 * (gap == 0)
            out["pairs"].append(dict(**head, first=ARMS[i], second=ARMS[j], **ci(win, "first_wins"),
                                     **ci(gap, "difference_s")))
            d, s = components(cube[:, i] - cube[:, j])
            out["variance"].append(dict(**head, quantity=f"{ARMS[i]} - {ARMS[j]}",
                                        draw_variance=round(d, 3), seed_variance=round(s, 3),
                                        draw_share=round(d / (d + s), 4) if d + s else None))
        cost = delay[:, ARMS.index("webster_nominal")] - delay[:, ARMS.index("webster_informed")]
        out["information"].append(dict(**head, **ci(cost, "misinformation_cost_s"),
                                       informed_better_draws=int((cost > 0).sum()), draws=count))
        lost = regret(delay[:, [ARMS.index(a) for a in SETS["primary"]]])
        for measure in ("js_divergence", "volume_ratio", "one_minus_ssim"):
            x = np.array([float(info[(*case, d)][measure]) for d in range(count)])
            for i, a in enumerate(SETS["primary"]):
                rho = spearman(x, lost[:, i])
                out["distance"].append(dict(**head, measure=measure, arm=a,
                                            spearman=None if rho is None else round(rho, 4)))
    return out
