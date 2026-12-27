"""Paired diagnostics for the two conditional follow-ups, excluding the pilot."""

import argparse
from collections import Counter, defaultdict
from statistics import fmean

import numpy as np
from analyse_information import ARMS, OUT, ROOT, read, save

POLICIES = tuple(a.removesuffix("_nominal") for a in ARMS)
MODES = ("random", "motorcycle", "corrected")
LIMIT = 420


def validate(rows, original):
    """Verify the study roster, schedule sharing, masks and baseline delay."""
    refs = {
        (r["seed"], r["arm"].removesuffix("_nominal")): r
        for r in original
        if r["arm"] in ARMS
        and r["level_veh_h"] == "2500"
        and int(r["draw"]) in range(1, 5)
    }
    if len(refs) != 120 or len(rows) != 312:
        raise ValueError("incomplete roster")
    groups = defaultdict(dict)
    windows = {}
    for r in rows:
        key = (r["seed"], r["arm"])
        mode = r["mode"]
        if key not in refs or mode in groups[key]:
            raise ValueError("unknown or duplicate replay")
        ref = refs[key]
        if any(
            ref[k] != r[k]
            for k in ("seed", "draw", "pattern", "cohort", "routes_sha256")
        ):
            raise ValueError("unpaired demand")
        delta = float(r["mean_delay_s"]) - float(ref["mean_delay_s"])
        if abs(delta - float(r["change_s"])) > 0.001 or (
            mode == "base" and abs(delta) > 0.001
        ):
            raise ValueError("baseline mismatch")
        for count, total in (("hidden", "scheduled"), ("hidden_in_cohort", "cohort")):
            expected = round(0.1 * int(r[total])) if mode in MODES else 0
            if int(r[count]) != expected:
                raise ValueError("unequal exposure")
        if mode == "override":
            start, end = int(r["begin_s"]), int(r["end_s"])
            if (
                not 720 <= start <= 1080
                or not 300 <= end - start <= 720
                or windows.setdefault(key[0], (start, end)) != (start, end)
            ):
                raise ValueError("unpaired takeover schedule")
            for name, span in (("recovery_s", 60), ("recovery_180_s", 180)):
                if r[name] != "censored" and not 0 <= int(r[name]) <= 2400 - end - span:
                    raise ValueError("invalid recovery time")
        groups[key][mode] = r
    for key in refs:
        expected = {"base", "override"}
        if key[1] == "max_pressure":
            expected.update(MODES)
        if set(groups[key]) != expected:
            raise ValueError("missing comparison")
    return groups


def paired(rows, metric):
    """Stratify by pattern, resample four draws with paired replicates intact."""
    clusters = defaultdict(list)
    for row in rows:
        clusters[row["pattern"], int(row["draw"])].append(metric(row))
    if (
        len({k[0] for k in clusters}) != 3
        or len(clusters) != 12
        or any(len(v) != 2 for v in clusters.values())
    ):
        raise ValueError("bad cluster design")
    means = np.array([fmean(clusters[k]) for k in sorted(clusters)]).reshape(3, 4)
    indices = np.random.default_rng(8163).integers(4, size=(5000, 3, 4))
    boot = means[np.arange(3)[None, :, None], indices].mean(axis=(1, 2))
    return tuple(
        round(float(x), 3) for x in (means.mean(), *np.quantile(boot, [0.025, 0.975]))
    )


def capped(value):
    return LIMIT if value == "censored" else min(int(value), LIMIT)


def report(groups):
    results = []
    for arm in POLICIES:
        sets = [v for (_, family), v in groups.items() if family == arm]
        comparisons = [("override", "base")]
        if arm == "max_pressure":
            comparisons.extend(
                [
                    ("random", "base"),
                    ("motorcycle", "base"),
                    ("motorcycle", "random"),
                    ("corrected", "motorcycle"),
                ]
            )
        for mode, reference in comparisons:
            rows = [d[mode] for d in sets]
            paired_ref = {d[mode]["seed"]: d[reference] for d in sets}
            item = {
                "arm": arm,
                "mode": mode,
                "reference": reference,
                "pairs": len(rows),
            }
            for name in [
                "mean_delay_s",
                "p95_delay_s",
                "a_green_s",
                "b_green_s",
                "a_gap_s",
                "b_gap_s",
            ]:

                def change(r, name=name, paired_ref=paired_ref):
                    return float(r[name]) - float(paired_ref[r["seed"]][name])

                avg, lo, hi = paired(rows, change)
                item[name] = avg
                if name == "mean_delay_s":
                    clean = [
                        r
                        for r in rows
                        if not int(r["teleports"])
                        and not int(paired_ref[r["seed"]]["teleports"])
                    ]
                    item.update(
                        lo_s=lo,
                        hi_s=hi,
                        lower_delay_pairs=sum(change(r) < 0 for r in rows),
                        teleport_free_pairs=len(clean),
                        teleport_free_delay_s=round(fmean(map(change, clean)), 3)
                        if clean
                        else "",
                    )
                if name in ("a_gap_s", "b_gap_s"):
                    item[name + "_lo"] = lo
                    item[name + "_hi"] = hi
            item.update(
                max_a_gap_s=max(int(r["a_gap_s"]) for r in rows),
                max_b_gap_s=max(int(r["b_gap_s"]) for r in rows),
                zero_service=sum(
                    min(int(r["a_green_s"]), int(r["b_green_s"])) == 0 for r in rows
                ),
                teleports=sum(int(r["teleports"]) for r in rows),
            )
            for metric in ("recovery_s", "recovery_180_s"):
                values = [r[metric] for r in rows]
                item[metric + "_capped_mean"] = (
                    round(fmean(map(capped, values)), 3) if mode == "override" else ""
                )
                item[metric + "_by420"] = (
                    sum(v != "censored" and int(v) <= LIMIT for v in values)
                    if mode == "override"
                    else ""
                )
                item[metric + "_censored"] = (
                    values.count("censored") if mode == "override" else ""
                )
            item["excess_600_veh_s"] = (
                round(fmean(int(r["excess_600_veh_s"]) for r in rows), 2)
                if mode == "override"
                else ""
            )
            results.append(item)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows = read(OUT / "follow.csv")
    result = report(validate(rows, read(ROOT / "r2/runs_medium.csv")))
    path = OUT / "follow_summary.csv"
    if args.check:
        if read(path) != [{k: str(v) for k, v in row.items()} for row in result]:
            raise ValueError("stale summary")
    else:
        save(path, result)
    print(Counter(r["mode"] for r in rows))
    print(
        {
            k: sum(int(r[k]) for r in rows)
            for k in (
                "collisions",
                "teleports",
                "signal_violations",
                "short_all_red",
                "unfinished",
                "never_inserted",
            )
        }
    )


if __name__ == "__main__":
    main()
