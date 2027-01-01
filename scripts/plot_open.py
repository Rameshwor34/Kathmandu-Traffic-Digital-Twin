"""Draw open/open.png from the committed runs. Needs matplotlib and numpy."""
import json

import numpy as np

import analyse_open as study

STYLE = {"actuated": ("#2C6E8F", "o", "Actuated"), "max_pressure": ("#B5482A", "s", "Max-pressure")}
ROWS = (("Perfect detection", ""), ("20% missed at random", "_loss20"), ("20% missed, motorcycles only", "_bikes20"),
        ("Camera dark 20% of the time", "_outage20"), ("40% missed at random", "_loss40"), ("40% missed, retuned", "_retuned40"),
        ("Camera dark 40% of the time", "_outage40"))


def interval(x):
    """95% bootstrap interval of a case-balanced mean, resampling draws within case."""
    rng = np.random.default_rng(study.SEED)
    c, n = x.shape
    boot = np.take_along_axis(x[None], rng.integers(0, n, (4000, c, n)), axis=2).mean(axis=(1, 2))
    return np.quantile(boot, (0.025, 0.975))


def draw(plt, letter=lambda ax, s: ax.set_title(s, loc="left", fontweight="bold")):
    summary = json.loads((study.OUT / "summary.json").read_text(encoding="utf8"))
    _, x = study.panel(study.read(study.OUT / "evaluation.csv"))
    fig = plt.figure(figsize=(7.0, 5.0), layout="constrained")
    grid = fig.add_gridspec(2, 2, height_ratios=(1.25, 1))
    a, b, c = fig.add_subplot(grid[0, :]), fig.add_subplot(grid[1, 0]), fig.add_subplot(grid[1, 1])
    for i, (_, tail) in enumerate(ROWS):
        for k, (f, (color, mark, name)) in enumerate(STYLE.items()):
            y, v = i + (k - 0.5) * 0.3, x[f + tail]
            a.plot(interval(v), [y, y], color=color, lw=1.4)
            a.plot(v.mean(), y, mark, color=color, ms=5, label=name if i == 0 else None)
    level = x["webster_truth"].mean()
    a.axvline(level, color="#6B6B6B", lw=0.9, ls="--", zorder=0)
    a.annotate("fixed plan that knows\nthe true flows", (level, -0.35), xytext=(5, 0), textcoords="offset points", fontsize=8, va="center")
    a.set_yticks(range(len(ROWS)), [r for r, _ in ROWS])
    a.invert_yaxis()
    a.set_xlabel("Mean delay (s per vehicle, 95% interval)")
    a.legend(frameon=False, loc="upper right", bbox_to_anchor=(1, 0.98))
    letter(a, "a")
    mix = summary["H"]["actuated_minus_max_pressure"]
    share = [100 * float(s) for s in mix]
    low, high = np.array([mix[s]["interval_s"] for s in mix]).T
    b.axhline(0, color="#6B6B6B", lw=0.7, zorder=0)
    b.fill_between(share, low, high, color="#4A4A4A", alpha=0.2, lw=0)
    b.plot(share, [mix[s]["mean_s"] for s in mix], color="#4A4A4A", marker="o", ms=4, lw=1.5)
    b.set_xticks(share)
    b.set_xlabel("Motorcycles (% of vehicles)")
    b.set_ylabel("Actuated − max-pressure\n(s per vehicle)")
    letter(b, "b")
    lengths = (5, 10, 20)
    for f, (color, mark, name) in STYLE.items():
        t = [summary["J"]["by_length"][f"{m} min"][f]["extra_delay"] for m in lengths]
        c.errorbar([m + (0.25 if f == "actuated" else -0.25) for m in lengths], [v["mean_s"] for v in t],
                   yerr=np.abs(np.array([v["interval_s"] for v in t]).T - [v["mean_s"] for v in t]),
                   color=color, marker=mark, ms=5, lw=1.4)
    c.set_xticks(lengths)
    c.set_ylim(0)
    c.set_xlabel("Length of the police takeover (min)")
    c.set_ylabel("Extra delay\n(s per vehicle)")
    letter(c, "c")
    return fig


if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    draw(plt).savefig(study.OUT / "open.png", dpi=250)
