"""Paired policy contrasts and discrete value-of-information diagnostics, in seconds/vehicle."""

import argparse
import csv
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "research/results/robustness"
OUT = ROOT / "information"
ARMS = ("fixed_time", "coordinated", "webster_nominal", "actuated", "max_pressure")
RATES = (0, 10, 20, 30, 40, 50)
ERRORS = (0, 10, 20, 30)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def save(path, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def information(costs, probabilities, channel):
    """Finite-state EVSI. Rows of channel give P(observation | state)."""
    costs, p, channel = (
        np.asarray(x, dtype=float) for x in (costs, probabilities, channel)
    )
    if (
        costs.ndim != 2
        or p.shape != (len(costs),)
        or channel.ndim != 2
        or len(channel) != len(costs)
        or not np.isfinite(costs).all()
        or np.any(p < 0)
        or np.any(channel < 0)
        or not np.isclose(p.sum(), 1)
        or not np.allclose(channel.sum(axis=1), 1)
    ):
        raise ValueError("invalid decision model")
    weighted = p[:, None] * costs
    return float(weighted.sum(axis=0).min() - (channel.T @ weighted).min(axis=1).sum())


def crossings(values):
    """Report every sign change, never extrapolate a crossing beyond tested miss rates."""
    points = []
    for i, v in enumerate(values):
        if v == 0:
            points.append(str(RATES[i]))
        if i and values[i - 1] * v < 0:
            points.append(f"{RATES[i - 1]}–{RATES[i]}")
    return ", ".join(points) or "none"


def register(db, row, arm, ref):
    k = row["pattern"], int(row["level_veh_h"]), int(row["draw"]), int(row["replicate"])
    match = (row["tier"], row["seed"], row["routes_sha256"], row["cohort"])
    if ref.setdefault(k, match) != match or (k, arm) in db:
        raise ValueError(f"unpaired or duplicate {k}, {arm}")
    v = float(row["mean_delay_s"])
    if not math.isfinite(v) or v < 0:
        raise ValueError("invalid delay")
    db[k, arm] = v


def volume_signal(costs, ratios, error):
    """Observed volume band. Split by draw so both replays stay together."""
    reported = np.asarray(ratios)[:, None] * (1 + np.array([-1, 1]) * error / 100)
    bins = np.digitize(reported, [0.9, 1.1])
    channel = np.eye(3)[bins].mean(axis=1)
    evsi = information(costs, np.full(len(costs), 1 / len(costs)), channel)
    gains = []
    for fold in range(4):
        test = np.arange(len(costs)) % 4 == fold
        train = ~test
        base = costs[train].mean(axis=0).argmin()
        choices = (channel[train].T @ costs[train]).argmin(axis=1)
        choices[channel[train].sum(axis=0) == 0] = base
        informed = (channel[test] * costs[test][:, choices]).sum(axis=1)
        gains.extend(costs[test, base] - informed)
    return round(evsi, 4), round(float(np.mean(gains)), 4)


def analyse_tier(tier, draws):
    db, ref = {}, {}
    for row in read(ROOT / "r2" / f"runs_{tier}.csv"):
        register(db, row, row["arm"], ref)
    for row in read(ROOT / "r3_regret" / f"runs_{tier}.csv"):
        register(db, row, "sat_" + row["arm"], ref)
    cases = sorted({k[:2] for k in ref})
    if len(cases) != 9 or len(ref) != 576 or any(k[0] != tier for k in ref.values()):
        raise ValueError("incomplete R2 design")
    ratios = {
        (r["pattern"], int(r["level_veh_h"]), int(r["draw"])): float(r["volume_ratio"])
        for r in read(ROOT / "r2" / f"draws_{tier}.csv")
    }
    voi = []
    for case in cases:

        def values(arm, case=case):
            return np.array(
                [[db[(*case, d, r), arm] for r in range(2)] for d in range(32)]
            )

        costs = np.stack([values(a).mean(axis=1) for a in ARMS], axis=1)
        sat = np.array([values("sat_" + a).mean() for a in ARMS])
        lane = information([costs.mean(axis=0), sat], [0.5, 0.5], np.eye(2))
        demand = information(costs, np.full(32, 1 / 32), np.eye(32))
        signals = {}
        for err in ERRORS:
            signals[f"band_evsi_{err}_s"], signals[f"band_holdout_{err}_s"] = (
                volume_signal(costs, [ratios[*case, d] for d in range(32)], err)
            )
        voi.append(
            {
                "tier": tier,
                "pattern": case[0],
                "level_veh_h": case[1],
                "lane_family_evpi_s": round(lane, 4),
                "draw_family_evpi_s": round(demand, 4),
                **signals,
                "nominal_minus_informed_s": round(
                    float(
                        (values("webster_nominal") - values("webster_informed")).mean()
                    ),
                    4,
                ),
            }
        )
    for rate in (10, 20):
        for row in read(ROOT / "r2_missed" / f"runs_{rate}_{tier}.csv"):
            register(db, row, row["arm"] + str(rate), ref)
    runs = read(OUT / f"runs_{tier}_{draws}.csv")
    if len(runs) != 162 * draws:
        raise ValueError("wrong run count")
    for row in runs:
        rate, err = int(row["miss_pct"]), int(row["volume_error_pct"])
        if rate:
            if rate not in RATES[3:] or err or row["arm"] not in ARMS[-2:]:
                raise ValueError("unexpected detector arm")
        elif (
            row["arm"] != "webster_forecast"
            or abs(err) not in ERRORS[1:]
            or (err > 0) != bool((int(row["draw"]) + int(row["replicate"])) % 2)
        ):
            raise ValueError("unexpected forecast arm")
        register(db, row, row["arm"] + str(rate or abs(err)), ref)
    keys = [(*case, d, r) for case in cases for d in range(draws) for r in range(2)]

    def series(arm):
        return np.array([db[k, arm] for k in keys])

    return voi, contrast(
        tier,
        series("webster_nominal"),
        [
            series("webster_informed" if not s else f"webster_forecast{s}")
            for s in ERRORS
        ],
        [series("actuated" + (str(q) if q else "")) for q in RATES],
        [series("max_pressure" + (str(q) if q else "")) for q in RATES],
    )


def interval(delta, external):
    """Conditional bootstrap. Keep both replicates in a draw and all nine design cells."""
    rng = np.random.default_rng(347)
    cells = delta[None, :] if external else delta.reshape(9, -1, 2).mean(axis=2)
    n = cells.shape[1]
    ids = rng.integers(n, size=(2000, *cells.shape))
    means = cells[np.arange(len(cells))[None, :, None], ids].mean(axis=(1, 2))
    return [round(float(x), 4) for x in np.quantile(means, [0.025, 0.975])]


def contrast(label, nominal, forecast, actuated, pressure=None):
    rows = []
    for err, w in zip(ERRORS, forecast):
        gap = [float((w - a).mean()) for a in actuated]
        # Choose a single policy on mean cost before learning individual outcomes.
        # Both investments start with nominal timing and impaired actuation.
        base = [min(nominal.mean(), a.mean()) for a in actuated]
        timing = [max(0, b - w.mean()) for b in base]
        repair = [max(0, b - actuated[0].mean()) for b in base]
        advantage = np.subtract(timing, repair)
        for j, q in enumerate(RATES):
            a = actuated[j]
            lo, hi = interval(w - a, pressure is None)
            rows.append(
                {
                    "study": label,
                    "forecast_error_pct": err,
                    "miss_pct": q,
                    "pairs": len(a),
                    "forecast_delay_s": round(float(w.mean()), 4),
                    "actuated_delay_s": round(float(a.mean()), 4),
                    "timed_minus_actuated_s": round(gap[j], 4),
                    "paired_lo_s": lo,
                    "paired_hi_s": hi,
                    "timing_option_s": round(float(timing[j]), 4),
                    "repair_option_s": round(float(repair[j]), 4),
                    "timing_minus_repair_s": round(float(advantage[j]), 4),
                    "option_equality_pct": crossings(advantage),
                    "forecast_gain_vs_nominal_s": round(float((nominal - w).mean()), 4),
                    "detector_repair_gain_s": round(float((a - actuated[0]).mean()), 4),
                    "pressure_delay_s": round(float(pressure[j].mean()), 4)
                    if pressure
                    else "",
                    "crossing_brackets_pct": crossings(gap),
                }
            )
    return rows


def external():
    runs = read(OUT / "resco.csv")
    if len(runs) != 132:
        raise ValueError("incomplete RESCO screen")
    out = []
    for city in ("cologne1", "ingolstadt1"):
        part = [r for r in runs if r["city"] == city]
        if len({(r["cohort"], r["routes_sha256"]) for r in part}) != 1:
            raise ValueError("demand changed")
        db = {
            (r["arm"], int(r["pct"]), int(r["seed"])): float(r["mean_delay_s"])
            for r in part
        }

        def series(arm, pct, db=db):
            return np.array([db[arm, pct, seed] for seed in range(601, 607)])

        # An identical plan cannot receive a nonzero causal effect. Reuse the
        # nominal outcome for identical splits. Keep raw replays as a noise check.
        splits = {(r["arm"], int(r["pct"]), int(r["seed"])): r["green_s"] for r in part}
        forecasts = [
            np.array(
                [
                    db["nominal", 0, seed]
                    if splits["forecast", s, seed] == splits["nominal", 0, seed]
                    else db["forecast", s, seed]
                    for seed in range(601, 607)
                ]
            )
            for s in ERRORS
        ]
        out.extend(
            contrast(
                city,
                series("nominal", 0),
                forecasts,
                [series("actuated", q) for q in RATES],
            )
        )
    return out


def plot(rows, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import TwoSlopeNorm

    labels = list(dict.fromkeys(r["study"] for r in rows))
    fig, axes = plt.subplots(
        len(labels), 1, figsize=(8, 2.3 * len(labels) + 1.5), squeeze=False
    )
    for ax, label in zip(axes[:, 0], labels):
        matrix = np.array(
            [r["timed_minus_actuated_s"] for r in rows if r["study"] == label]
        ).reshape(4, 6)
        extent = max(abs(matrix.min()), abs(matrix.max()), 0.01)
        ax.imshow(
            matrix, cmap="RdBu_r", norm=TwoSlopeNorm(0, -extent, extent), aspect="auto"
        )
        ax.set(
            xticks=range(6),
            xticklabels=RATES,
            yticks=range(4),
            yticklabels=ERRORS,
            ylabel="Error (%)",
        )
        ax.set_title(
            label
            if label.endswith("1")
            else "Kathmandu · " + label + " demand uncertainty",
            loc="left",
        )
        for (y, x), v in np.ndenumerate(matrix):
            ax.text(
                x,
                y,
                f"{v:+.1f}",
                ha="center",
                va="center",
                color="white" if abs(v) > 0.55 * extent else "#122430",
                bbox={
                    "facecolor": ax.images[0].cmap(ax.images[0].norm(v)),
                    "edgecolor": "none",
                    "pad": 1,
                },
            )
        if matrix.min() < 0 < matrix.max():
            ax.contour(matrix, levels=[0], colors="black", linewidths=1.5)
    axes[-1, 0].set_xlabel("Missed vehicles (%)")
    fig.suptitle(
        "Timed plan minus actuated delay (s/vehicle)\nBlue favors timing · Red favors actuation · Black marks interpolated equality"
    )
    fig.tight_layout()
    fig.savefig(path, dpi=145)
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draws", type=int, default=2, choices=range(1, 33))
    args = p.parse_args()
    voi, surface = [], []
    for tier in ("low", "medium", "high"):
        v, s = analyse_tier(tier, args.draws)
        voi.extend(v)
        surface.extend(s)
    surface.extend(external())
    save(OUT / "information.csv", voi)
    save(OUT / f"surface_{args.draws}.csv", surface)
    plot(surface, OUT / f"surface_{args.draws}.png")


if __name__ == "__main__":
    main()
