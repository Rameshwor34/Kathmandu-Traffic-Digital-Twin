"""Render all four manuscript figures from published tables. All demand is synthetic."""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA, FIG = ROOT / "research/results/robustness", ROOT / "research/figures/out"
PATTERNS = {"balanced": "Balanced", "north_south": "North–south", "to_centre": "To centre"}
BLUE, GREEN, ORANGE, GREY = "#0072B2", "#008262", "#D55E00", "#6B6B6B"
plt.rcParams.update({"font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "xtick.labelsize": 7.5,
                     "ytick.labelsize": 7.5, "legend.fontsize": 8, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titlelocation": "left", "legend.frameon": False,
                     "pdf.fonttype": 42})


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"{name}.png", dpi=300)
    fig.savefig(FIG / f"{name}.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def baseline():
    rows = [r for r in read(DATA.parent / "s8/summary.csv") if r["metric"] == "mean_delay_s"]
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.85), sharey=True)
    fig.subplots_adjust(left=.09, right=.98, bottom=.19, top=.78, wspace=.09)
    arms = [("fixed_time", "Fixed", "#475569"), ("coordinated", "Coordinated", "#B75590"),
            ("webster", "Webster", ORANGE), ("actuated", "Actuated", BLUE),
            ("max_pressure", "Max-pressure", GREEN)]
    for ax, (pattern, title) in zip(axes, PATTERNS.items()):
        for (arm, label, color), marker in zip(arms, "osD^v"):
            part = sorted((r for r in rows if r["pattern"] == pattern and r["controller"] == arm),
                          key=lambda r: int(r["level_veh_h"]))
            x, y, lo, hi = np.array([[float(r[k]) for k in ("level_veh_h","mean","low","high")]
                                      for r in part]).T
            ax.plot(x, y, label=label, color=color, marker=marker, ms=3.5, lw=1)
            ax.fill_between(x, lo, hi, color=color, alpha=.14)
            growing = [int(r["growing_seeds"]) > 0 for r in part]
            ax.scatter(x[growing], y[growing], s=48, facecolors="none", edgecolors=color, lw=.65)
        ax.set_xticks(x, [f"{int(n):,}" for n in x])
        ax.set_title(title)
        ax.grid(axis="y", alpha=.2)
    axes[0].set_ylim(0, max(float(r["high"]) for r in rows)*1.07)
    axes[0].set_ylabel("Mean delay (s/vehicle)")
    axes[1].set_xlabel("Scheduled demand (vehicles/h)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper center", ncol=5, columnspacing=1.2)
    save(fig, "F8")


def retuning():
    delay = defaultdict(dict)
    for r in read(DATA / "r1/confirmation.csv"):
        for rule in r["rules"].split("+"):
            delay[rule, r["pattern"], int(r["level_veh_h"]), r["family"]][int(r["seed"])] = float(
                r["mean_delay_s"])
    picks = np.random.default_rng(511).integers(20, size=(10000, 20))
    levels = [1000, 1500, 2000, 2500, 3000]
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.75), sharey=True)
    fig.subplots_adjust(left=.115, right=.99, bottom=.18, top=.78, wspace=.08)
    for ax, (pattern, title) in zip(axes, PATTERNS.items()):
        ax.axhline(0, color=GREY, lw=.8)
        for rule, label, color, marker, shift in (("s8", "Original settings", GREY, "o", -45),
                                                  ("global", "Retuned settings", BLUE, "s", 45)):
            gaps = [np.array([delay[rule, pattern, k, "actuated"][s] - delay[rule, pattern, k, "max_pressure"][s]
                              for s in range(511, 531)]) for k in levels]
            mean = np.array([g.mean() for g in gaps])
            low, high = np.array([np.percentile(g[picks].mean(axis=1), [2.5, 97.5]) for g in gaps]).T
            ax.errorbar(np.array(levels) + shift, mean, [mean - low, high - mean], color=color, marker=marker,
                        ms=4.5, lw=1, capsize=2, mfc="white" if rule == "s8" else color, label=label)
        ax.set_yscale("symlog", linthresh=10, linscale=1)
        ax.set_yticks([-100, -30, -10, -5, 0, 5, 10, 30], ["−100", "−30", "−10", "−5", "0", "5", "10", "30"])
        ax.minorticks_off()
        ax.set_ylim(-190, 75)
        ax.set_xticks(levels, ["1,000", "1,500", "2,000", "2,500", "3,000"])
        ax.set_title(title)
    axes[0].set_ylabel("Actuated − max-pressure\nmean delay (s)")
    axes[1].set_xlabel("Demand (vehicles/h)")
    axes[0].text(950, 38, "Max-pressure faster", fontsize=7.5, color=GREY)
    axes[0].text(950, -150, "Actuated faster", fontsize=7.5, color=GREY)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", ncol=2, bbox_to_anchor=(.085, 1.0))
    save(fig, "F14")


def uncertainty():
    tiers = {"low": 0.10, "medium": 0.20, "high": 0.30}
    leaders = [r for r in read(DATA / "r2/leaders.csv") if r["choice_set"] == "primary"]
    arms = [r for r in read(DATA / "r2/arms.csv") if r["choice_set"] == "primary"]
    fig, (left, right) = plt.subplots(1, 2, figsize=(7.0, 3.0), width_ratios=(1, 1.35))
    fig.subplots_adjust(left=.08, right=.99, bottom=.17, top=.84, wspace=.27)
    marks = {"max_pressure": (GREEN, "^"), "actuated": (BLUE, "s")}
    names = {"actuated": "Actuated", "max_pressure": "Max-pressure", "webster_nominal": "Webster (nominal)"}
    for x, tier in enumerate(tiers):
        rows = sorted((r for r in leaders if r["tier"] == tier), key=lambda r: float(r["wilson_low"]))
        for i, r in enumerate(rows):
            # The legacy table reports only the first argmax in a frequency tie.
            matches = [a for a in arms if all(a[k] == r[k] for k in ("tier","pattern","level_veh_h"))
                       and float(a["p_best"]) == float(r["p_best"])]
            color, marker = (GREY, "D") if len(matches) > 1 else marks[r["leader"]]
            left.plot(x + (i - 4) * .075, float(r["wilson_low"]), marker, color=color, ms=5,
                      mfc=color if r["robust"] == "yes" else "white")
    left.axhline(.80, color=GREY, lw=.9, ls="--")
    left.text(2.42, .866, "Pooled rule at 0.80", ha="right", fontsize=7.5, color=GREY)
    left.set(ylim=(.25, .95), xlim=(-.45, 2.45), ylabel="Wilson lower bound on win share")
    left.set_title("a   Frequency of winning")
    for x, tier in enumerate(tiers):
        for k, (arm, color, marker) in enumerate((("actuated", BLUE, "s"), ("max_pressure", GREEN, "^"),
                                                  ("webster_nominal", ORANGE, "D"))):
            y = np.sort([float(r["regret_s"]) for r in arms if (r["tier"], r["arm"]) == (tier, arm)])
            center = x + (k - 1) * .27
            right.plot(center + np.linspace(-.08, .08, len(y)), y, marker, color=color, ms=4, mfc="white",
                       label=names[arm] if not x else None)
            right.plot([center - .11, center + .11], [np.median(y)] * 2, color=color, lw=2.2)
    right.set_yscale("symlog", linthresh=1, linscale=.5)
    right.set_yticks([0, 1, 3, 10, 30, 100], ["0", "1", "3", "10", "30", "100"])
    right.minorticks_off()
    right.set(ylim=(-.15, 420), xlim=(-.45, 2.45), ylabel="Mean regret (s)")
    right.set_title("b   Mean regret by demand case")
    right.legend(loc="upper left", ncol=3, handletextpad=0, columnspacing=.6, borderaxespad=0, fontsize=7.5)
    for ax in (left, right):
        ax.set_xticks(range(3), [f"{t.capitalize()}\nCV {v:.2f}" for t, v in tiers.items()])
    save(fig, "F15")


def imagery():
    """Nominal cases on the mapped lanes (R1) and on the lanes read from imagery (R3m), ten shared seeds."""
    rows = [r for r in read(DATA / "r3/arms.csv") if r["condition"] == "imagery"]
    levels = [1500, 2000, 2500]
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.75), sharey=True)
    fig.subplots_adjust(left=.085, right=.99, bottom=.18, top=.78, wspace=.08)
    for ax, (pattern, title) in zip(axes, PATTERNS.items()):
        for arm, name, color, marker in (("max_pressure", "Max-pressure", GREEN, "^"), ("actuated", "Actuated", BLUE, "s")):
            picked = {int(r["level_veh_h"]): r for r in rows if (r["pattern"], r["arm"]) == (pattern, arm)}
            for key, source, style, fill in (("baseline_s", "mapped lanes", "--", "white"),
                                             ("delay_s", "lanes from imagery", "-", color)):
                ax.plot(levels, [float(picked[k][key]) for k in levels], style, color=color, marker=marker, ms=5, lw=1.2,
                        mfc=fill, label=f"{name}, {source}")
        ax.set_yscale("log")
        ax.set_yticks([40, 60, 100, 200], ["40", "60", "100", "200"])
        ax.minorticks_off()
        ax.set_ylim(36, 230)
        ax.set_xlim(1400, 2600)
        ax.set_xticks(levels, ["1,500", "2,000", "2,500"])
        ax.set_title(title)
    axes[0].set_ylabel("Mean delay (s)")
    axes[1].set_xlabel("Demand (vehicles/h)")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", ncol=2, bbox_to_anchor=(.07, 1.02),
               columnspacing=1.5, labelspacing=.25)
    save(fig, "F16")


if __name__ == "__main__":
    baseline()
    retuning()
    uncertainty()
    imagery()
