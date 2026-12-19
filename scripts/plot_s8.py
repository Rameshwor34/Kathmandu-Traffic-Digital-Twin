"""Render S8 figures F7–F12 after analyse_s8.py. All demand is synthetic."""
import csv
import json
from itertools import combinations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from analyse_s8 import OUT
from traffic_twin.study import LEVELS, ROOT, SWEEP, results, sha
from traffic_twin.sumo.demand_scenarios import DEFAULT_MIX

FIG = ROOT / "research/figures/out"
NAMES = {"fixed_time": "Fixed", "coordinated": "Coordinated", "webster": "Webster",
         "actuated": "Actuated", "max_pressure": "Max-pressure"}
COLORS = ["#475569", "#CC79A7", "#D55E00", "#0072B2", "#008262"]
PATTERNS = {"balanced": "Balanced", "north_south": "North–south", "to_centre": "To centre"}


def save(fig, name, title, caption):
    fig.suptitle(title, x=.065, y=.98, ha="left", weight="bold", fontsize=15)
    fig.text(.065, .035, "SUMO  •  Synthetic, uncalibrated demand  •  Seeds 201–212     |     " + caption,
             fontsize=8, color="#374151")
    for ext in ("png", "pdf"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=300, metadata={"CreationDate": None} if ext == "pdf" else {})
    plt.close(fig)


def trends(table, metrics, number, title):
    fig, axes = plt.subplots(len(metrics), 3, squeeze=False, figsize=(12, 2.9*len(metrics)+1.6),
                             sharey="row")
    fig.subplots_adjust(left=.075, bottom=.15, top=1-.95/fig.get_figheight(), hspace=.4)
    for i, (metric, label) in enumerate(metrics.items()):
        for j, (pattern, display) in enumerate(PATTERNS.items()):
            ax = axes[i, j]
            if i == 0:
                ax.set_title(display)
            if not j:
                ax.set_ylabel(label)
            for k, name in enumerate(NAMES):
                rows = [r for r in table if r["metric"] == metric and r["controller"] == name
                        and r["pattern"] == pattern]
                x, y, lo, hi = np.array([[float(r[key]) for key in ("level_veh_h", "mean", "low", "high")]
                                         for r in rows]).T
                ax.plot(x, y, color=COLORS[k], label=NAMES[name], marker="osD^v"[k], ms=4)
                ax.fill_between(x, lo, hi, color=COLORS[k], alpha=.13)
                growing = [int(r["growing_seeds"]) > 0 for r in rows]
                ax.scatter(x[growing], y[growing], s=69, facecolors="none", edgecolors=COLORS[k])
            ax.set_xticks(LEVELS)
            ax.grid(axis="y", alpha=.2)
        ceiling = max(float(r["high"]) for r in table if r["metric"] == metric)
        axes[i, 0].set_ylim(0, ceiling * 1.07)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper center", ncol=5,
               bbox_to_anchor=(.5, 1-.35/fig.get_figheight()), frameon=False)
    save(fig, number, title, "Demand (veh/h)  •  95% bootstrap bands  •  Rings indicate growing load")


def design():
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 4), gridspec_kw={"width_ratios": [1.7, 1]})
    fig.subplots_adjust(left=.13, right=.95, bottom=.22, top=.76, wspace=.55)
    for i in range(3):
        ax.scatter(LEVELS, [i]*5, color="#0072B2", s=420)
        for x in LEVELS:
            ax.text(x, i, "12", ha="center", va="center", color="white", fontsize=9)
    ax.set(yticks=range(3), yticklabels=PATTERNS.values(), xticks=LEVELS, ylim=(2.5, -.5),
           xlim=(800, 3200), xlabel="Scheduled demand (veh/h)", title="Shared seeds per condition")
    bars = bx.barh([k.replace("_", " ").capitalize() for k in DEFAULT_MIX],
                   np.array(list(DEFAULT_MIX.values()))*100, color="#008262")
    bx.bar_label(bars, fmt="%g%%", padding=4)
    bx.set(xlim=(0, 55), xticks=[], title="Assumed vehicle shares")
    bx.invert_yaxis()
    save(fig, "F7", "Demand design", "Five controllers share each route file")


def heatmaps(tables):
    keys = [(p, level) for p in PATTERNS for level in LEVELS]
    labels = [f"{PATTERNS[p]} {level}" for p, level in keys]
    ranks = np.zeros((15, 5))
    tau = np.eye(15)
    pairs = list(combinations(sorted(NAMES), 2))
    adjusted = np.zeros((15, len(pairs)))
    for r in tables["summary"]:
        if r["metric"] == "mean_delay_s":
            ranks[keys.index((r["pattern"], int(r["level_veh_h"]))),
                  list(NAMES).index(r["controller"])] = int(r["rank"])
    for r in tables["stability"]:
        a, b = [keys.index((r["pattern_"+s], int(r["level_"+s]))) for s in "ab"]
        tau[a, b] = tau[b, a] = float(r["tau_b"] or "nan")
    for r in tables["comparisons"]:
        if r["metric"] == "mean_delay_s":
            adjusted[keys.index((r["pattern"], int(r["level_veh_h"]))),
                     pairs.index((r["first"], r["second"]))] = float(r["p_holm"])
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 7), sharey=True, gridspec_kw={"width_ratios": [1, 2]})
    fig.subplots_adjust(left=.16, bottom=.27, top=.88, wspace=.08)
    ax.imshow(ranks, cmap="Blues_r", vmin=1, vmax=6, aspect="auto")
    ax.set_yticks(range(15), labels)
    ax.set_xticks(range(5), NAMES.values(), rotation=45, ha="right")
    for (i, j), value in np.ndenumerate(ranks):
        ax.text(j, i, str(int(value)), ha="center", va="center", color="white" if value < 3 else "black")
    img = bx.imshow(tau, cmap="RdBu", vmin=-1, vmax=1, aspect="auto")
    bx.set_xticks(range(15), labels, rotation=60, ha="right", fontsize=9)
    fig.colorbar(img, ax=bx, label="Kendall τ-b")
    save(fig, "F10", "Mean delay rank and agreement between rankings", "Demand in veh/h  •  Rank 1 is lowest delay")

    fig, ax = plt.subplots(figsize=(12, 8))
    fig.subplots_adjust(left=.16, right=.97, bottom=.29, top=.91)
    ax.imshow(adjusted < .05, cmap="Blues", vmin=0, vmax=1.15, aspect="auto")
    ax.set_yticks(range(15), labels)
    ax.set_xticks(range(10), [f"{NAMES[a]} vs {NAMES[b]}" for a, b in pairs], rotation=43, ha="right")
    for (i, j), value in np.ndenumerate(adjusted):
        ax.text(j, i, f"{value:.3f}", ha="center", va="center", color="white" if value < .05 else "black")
    save(fig, "F11", "Mean delay comparisons by demand (veh/h)", "Blue indicates Holm-adjusted p < 0.05 across 40 tests per row")


def sensitivity(rows):
    fig, axes = plt.subplots(1, 3, figsize=(12, 5), sharey=True)
    fig.subplots_adjust(left=.08, bottom=.28, top=.81)
    for ax, (pattern, label) in zip(axes, PATTERNS.items()):
        for i, name in enumerate(NAMES):
            points = sorted((int(r["seed"]), float(r["mean_delay_s"])) for r in rows
                            if r["pattern"] == pattern and r["controller"] == name and int(r["level_veh_h"]) == 2500)
            ax.scatter(i + np.linspace(-.18, .18, len(points)), [y for _, y in points], s=18, color=COLORS[i])
        ax.set_xticks(range(5), NAMES.values(), rotation=42, ha="right")
        ax.set_title(label)
        ax.grid(axis="y", alpha=.2)
    axes[0].set_ylabel("Mean delay (s/vehicle)")
    save(fig, "F12", "Seed sensitivity at 2,500 vehicles/hour", "One point per seed, ordered left to right")


def main():
    rows, manifest = results(SWEEP)
    report = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
    if report["runs_csv_sha256"] != manifest["runs_csv_sha256"]:
        raise ValueError("stale analysis")
    tables = {}
    for name, digest in report["tables"].items():
        path = OUT / name
        if sha(path) != digest:
            raise ValueError(f"changed table {name}")
        with path.open(encoding="utf-8", newline="") as stream:
            tables[path.stem] = list(csv.DictReader(stream))
    FIG.mkdir(exist_ok=True, parents=True)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "font.size": 10, "axes.titlesize": 11, "pdf.fonttype": 42})
    design()
    trends(tables["summary"], {"mean_delay_s": "Delay (s/vehicle)"}, "F8", "Mean delay by scheduled demand")
    trends(tables["summary"], {"throughput_veh_h": "Throughput (veh/h)", "mean_queue_veh": "Queue (vehicles)"},
           "F9", "Throughput and mean queue by scheduled demand")
    heatmaps(tables)
    sensitivity(rows)
    print(FIG)


if __name__ == "__main__":
    main()
