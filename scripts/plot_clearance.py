"""Vector figure from the horizon audit's derived tables."""
from plot_robustness import BLUE, DATA, GREEN, ORANGE, np, plt, read, save


def plot():
    root = DATA / "clearance"
    rows = read(root / "curve.csv")
    counts = {r["arm"]: int(r["trips"]) for r in read(root / "residuals.csv") if r["city"] == "kt"}
    caps = [int(r["cap"]) / 60 for r in rows]
    fig, (a, b) = plt.subplots(1, 2, figsize=(7, 2.94))
    fig.subplots_adjust(left=.09, right=.985, bottom=.18, top=.76, wspace=.32)
    for ax in (a, b):
        ax.grid(axis="y", color="#D9E2E4", lw=.5)
        ax.set_axisbelow(True)
        ax.set_xlim(0, 60)
        ax.set_xticks([0, 5, 20, 40, 60])
    a.set_title("A   Delays recorded after one hour", fontweight="bold")
    for arm, title, color, style in (("actuated", "Actuation", BLUE, "-"),
                                     ("max_pressure", "Pressure", GREEN, "--")):
        a.plot(caps, [100 * int(r[arm]) / counts[arm] for r in rows], color=color,
               lw=1.8, ls=style, label=title)
    a.set_ylim(0, 102)
    a.set_ylabel("Incomplete trips above threshold (%)")
    a.set_xlabel("Additional delay threshold (min)")
    b.set_title("B   Could the choice reverse?", fontweight="bold")
    b.axhline(0, color="#173242", lw=.7)
    for field, title, color, style in (("initial", "At one hour", ORANGE, "-"),
                                        ("extended", "After extension", "#324B67", "--")):
        b.plot(caps, [float(r[field]) for r in rows], lw=1.8, ls=style, color=color, label=title)
    b.set_xlabel("Assumed cap on further delay (min)")
    b.set_ylabel("Worst adverse gap (s/vehicle)")
    for ax in (a, b):
        ax.legend(loc="upper left", bbox_to_anchor=(0, 1.35), ncol=2, handlelength=1.7,
                  columnspacing=1.15, borderaxespad=0)
    save(fig, "F17")


if __name__ == "__main__":
    plot()
