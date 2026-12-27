"""Check completion, tail risk and sensitivity to SUMO events in the 32-draw grid."""

from statistics import fmean

from analyse_information import ERRORS, OUT, RATES, ROOT, read, save


def diagnostics(tier):
    arms = {}
    for row in read(ROOT / "r2" / f"runs_{tier}.csv"):
        if row["arm"] in ("actuated", "webster_informed"):
            arms[row["arm"], 0, int(row["seed"])] = row
    for rate in (10, 20):
        for row in read(ROOT / "r2_missed" / f"runs_{rate}_{tier}.csv"):
            if row["arm"] == "actuated":
                arms["actuated", rate, int(row["seed"])] = row
    for row in read(OUT / f"runs_{tier}_32.csv"):
        if row["arm"] == "max_pressure":
            continue
        rate = int(row["miss_pct"])
        arms[
            "actuated" if rate else "webster_informed",
            rate or abs(int(row["volume_error_pct"])),
            int(row["seed"]),
        ] = row
    seeds = sorted({key[-1] for key in arms})
    if len(seeds) != 576 or len(arms) != 5760:
        raise ValueError("incomplete stress grid")
    results = []
    for error in ERRORS:
        for rate in RATES:
            pairs = [
                (arms["webster_informed", error, s], arms["actuated", rate, s])
                for s in seeds
            ]

            def gap(sample, key="mean_delay_s"):
                return (
                    round(fmean(float(w[key]) - float(a[key]) for w, a in sample), 4)
                    if sample
                    else None
                )

            result = {
                "tier": tier,
                "error_pct": error,
                "miss_pct": rate,
                "gap_s": gap(pairs),
                "mean_p95_gap_s": gap(pairs, "p95_delay_s"),
            }
            for name, keys in (
                ("clean", ("collisions", "short_all_red", "signal_violations")),
                ("no_teleport", ("teleports",)),
                ("complete", ("unfinished", "never_inserted")),
            ):
                subset = [
                    pair
                    for pair in pairs
                    if all(int(r[k]) == 0 for r in pair for k in keys)
                ]
                result[name + "_pairs"] = len(subset)
                result[name + "_gap_s"] = gap(subset)
            for i, arm in enumerate(("timed", "actuated")):
                result[arm + "_finished_pct"] = round(
                    100
                    * sum(int(p[i]["finished"]) for p in pairs)
                    / sum(int(p[i]["cohort"]) for p in pairs),
                    3,
                )
            results.append(result)
    return results


if __name__ == "__main__":
    rows = [r for tier in ("low", "medium", "high") for r in diagnostics(tier)]
    for row, source in zip(rows, read(OUT / "surface_32.csv")[:72], strict=True):
        if row["gap_s"] != float(source["timed_minus_actuated_s"]):
            raise ValueError("pair reconstruction failed")
    save(OUT / "sensitivity.csv", rows)
