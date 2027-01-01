"""Draw margin/margin.png from the committed runs. Needs matplotlib and numpy."""
import json
import math

import numpy as np

import analyse_margin as study

NAMES = {("count_xm", "count_x1"): "Padded count − plain count",
         ("true_xm", "true_x1"): "Padded truth − truth",
         ("count_x1", "true_x1"): "Plain count − truth",
         ("count_ceiling", "count_xm"): "Longest cycle − padded count",
         ("count_xm", "actuated"): "Padded count − actuated"}


def paired_curve():
    """Delay minus the delay at k = 1, with a bootstrap interval over draws within each case."""
    arms = [f"k{k:g}" for k in study.GRID]
    _, delay, _, _ = study.panel(study.read("development.csv"), arms)
    diff = (delay - delay[..., [arms.index("k1")]]).mean(axis=2)
    c, d, n = diff.shape
    rng = np.random.default_rng(study.SEED)
    boot = np.stack([diff[np.arange(c)[:, None], rng.integers(0, d, (c, d))].mean(axis=(0, 1))
                     for _ in range(4000)])
    return diff.mean(axis=(0, 1)), np.quantile(boot, (0.025, 0.975), axis=0)


def draw(plt, letter=lambda ax, s: ax.set_title(s, loc="left", fontweight="bold")):
    mean, (low, high) = paired_curve()
    grid = np.array(study.GRID)
    summary = json.loads((study.OUT / "summary.json").read_text())
    sd = study.error_model()["common_sd"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(6.8, 2.9), width_ratios=(1.15, 1), layout="constrained")
    a.axhline(0, color="#6B6B6B", lw=0.7, zorder=0)
    a.axvspan(math.exp(-2 * sd), math.exp(2 * sd), color="#E3A857", alpha=0.35, lw=0)
    keep = grid >= 0.6
    a.fill_between(grid[keep], low[keep], high[keep], color="#2C6E8F", alpha=0.22, lw=0)
    a.plot(grid[keep], mean[keep], color="#2C6E8F", marker="o", ms=3.5, lw=1.5)
    a.set_xscale("log")
    a.set_xticks([0.6, 0.8, 1, 1.3, 2, 3.2], ["0.6", "0.8", "1", "1.3", "2", "3.2"])
    a.minorticks_off()
    a.set_xlabel("Planned traffic ÷ true traffic")
    a.set_ylabel("Extra delay (s per vehicle)")
    a.annotate("usual shared error\nof a one-day count", (1.16, 30), fontsize=8)
    letter(a, "a")
    tests = [t for t in summary["tests"] if (t["first"], t["second"]) in NAMES]
    for i, t in enumerate(tests):
        main = (t["first"], t["second"]) == ("count_xm", "count_x1")
        color = "#B5482A" if main else "#4A4A4A"
        b.plot(t["ci95_s"], [i, i], color=color, lw=1.6)
        b.plot(t["mean_s"], i, "o", color=color, ms=5)
    b.axvline(0, color="#6B6B6B", lw=0.7, zorder=0)
    b.set_yticks(range(len(tests)), [NAMES[t["first"], t["second"]] for t in tests])
    b.invert_yaxis()
    b.margins(y=0.12)
    b.set_xlabel("Change in delay (s per vehicle, 95% interval)")
    letter(b, "b")
    return fig


if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    draw(plt).savefig(study.OUT / "margin.png", dpi=300)
