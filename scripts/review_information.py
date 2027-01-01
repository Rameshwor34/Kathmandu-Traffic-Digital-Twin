"""Build or check the supplement's evidence ledger from the public tables."""

import argparse
import hashlib
import json
import re
from statistics import fmean

import analyse_follow as follow
import analyse_information as a
import analyse_margin
import analyse_open
import partial_repair
import review_signed_volume
import review_timing
import check_information
import joint_information
import numpy as np
from analyse_information import OUT, ROOT, read, save

PAPER = ROOT.parents[1] / "paper"
TIERS = ("low", "medium", "high")


def verify(name, rows):
    expected = [
        {k: "" if v is None else str(v) for k, v in row.items()} for row in rows
    ]
    if read(OUT / name) != expected:
        raise ValueError(f"cannot reproduce {name}")


def gate_stats(rows, draws):
    refs = {
        (r["pattern"], r["draw"], r["seed"]): r
        for r in read(ROOT / "r2/runs_medium.csv")
        if r["arm"] == "max_pressure"
        and r["level_veh_h"] == "2500"
        and int(r["draw"]) in draws
    }
    clusters = {}
    for r in rows:
        ref = refs.pop((r["pattern"], r["draw"], r["seed"]))
        gain = float(r["baseline_s"]) - float(r["mean_delay_s"])
        if (
            any(ref[k] != r[k] for k in ("routes_sha256", "cohort"))
            or ref["mean_delay_s"] != r["baseline_s"]
            or ref["teleports"] != r["baseline_teleports"]
            or ref["unfinished"] != r["baseline_unfinished"]
            or abs(gain - float(r["saved_s"])) > 1e-6
            or not (
                0
                <= int(r["gate_actions"])
                <= int(r["warning_decisions"])
                <= int(r["blocked_seconds"])
            )
            or int(r["gate_actions"])
            != int(r["changed_switches"]) + int(r["changed_holds"])
            or (gain and not int(r["gate_actions"]))
        ):
            raise ValueError("invalid gate pair")
        clusters.setdefault((r["pattern"], int(r["draw"])), []).append(gain)
    if (
        refs
        or len(clusters) != 3 * len(draws)
        or any(len(v) != 2 for v in clusters.values())
    ):
        raise ValueError("incomplete gate design")
    means = np.array([fmean(clusters[k]) for k in sorted(clusters)]).reshape(
        3, len(draws)
    )
    idx = np.random.default_rng(8163).integers(len(draws), size=(5000, *means.shape))
    boot = means[np.arange(3)[None, :, None], idx].mean(axis=(1, 2))
    gains = np.array([float(r["saved_s"]) for r in rows])

    def total(k):
        return sum(int(r[k]) for r in rows)

    clean = [
        float(r["saved_s"])
        for r in rows
        if not (int(r["baseline_teleports"]) or int(r["teleports"]))
    ]
    return dict(
        pairs=len(rows),
        blocked_runs=sum(int(r["blocked_seconds"]) > 0 for r in rows),
        blocked_seconds=total("blocked_seconds"),
        warnings=total("warning_decisions"),
        changed=total("gate_actions"),
        affected=sum(int(r["gate_actions"]) > 0 for r in rows),
        improved=int((gains > 0).sum()),
        worse=int((gains < 0).sum()),
        saved_and_95=[
            round(float(x), 4)
            for x in (means.mean(), *np.quantile(boot, [0.025, 0.975]))
        ],
        best=float(gains.max()),
        worst=float(gains.min()),
        omit_best=round(float((gains.sum() - gains.max()) / (len(gains) - 1)), 4),
        no_teleports=[len(clean), round(fmean(clean), 4) if clean else None],
        **{
            k: total(k)
            for k in (
                "baseline_teleports",
                "teleports",
                "collisions",
                "short_all_red",
                "signal_violations",
                "baseline_unfinished",
                "unfinished",
            )
        },
    )


def ledger():
    claims = []

    def add(label, file, kind, value, date="2026-12-28"):
        source = (OUT / file).resolve()
        claims.append(
            {
                "claim_id": f"I{len(claims) + 1:02}",
                "claim": label,
                "data_label": kind,
                "output_file": source.relative_to(ROOT.parents[2]).as_posix(),
                # Public CSV and JSON tables use Git's LF text convention.
                "output_sha256": hashlib.sha256(
                    source.read_bytes().replace(b"\r\n", b"\n")
                ).hexdigest(),
                "value": json.dumps(value, ensure_ascii=False),
                "script": "python scripts/review_information.py",
                "verified_by": "Recomputed from linked public tables",
                "verified_on": date,
            }
        )

    grid, info, sensitivity = [], [], []
    for tier in TIERS:
        v, s = a.analyse_tier(tier, 32)
        grid.extend(s)
        info.extend(v)
        sensitivity.extend(check_information.diagnostics(tier))
    verify("information.csv", info)
    verify("surface_32.csv", grid + a.external())
    verify("sensitivity.csv", sensitivity)
    add(
        "Zero-error gaps at 0/10/20/30% missed with intervals by tier",
        "surface_32.csv",
        "simulated",
        [
            [
                r["study"],
                r["miss_pct"],
                r["timed_minus_actuated_s"],
                r["paired_lo_s"],
                r["paired_hi_s"],
            ]
            for r in grid
            if not r["forecast_error_pct"] and r["miss_pct"] <= 30
        ],
    )
    add(
        "Crossing brackets by increasing error, timing and repair at half missed, repair weak wins",
        "surface_32.csv",
        "simulated",
        [
            [r["crossing_brackets_pct"] for r in grid if not r["miss_pct"]],
            [
                [r["timing_option_s"], r["repair_option_s"]]
                for r in grid
                if r["miss_pct"] == 50 and not r["forecast_error_pct"]
            ],
            sum(r["timing_minus_repair_s"] <= 0 for r in grid),
        ],
    )
    add(
        "Sign changes excluding collision or signal issues, teleports, incomplete trips and low-tier 30% example",
        "sensitivity.csv",
        "derived",
        [
            *[
                sum(r[k] is not None and r[k] * r["gap_s"] < 0 for r in sensitivity)
                for k in ("clean_gap_s", "no_teleport_gap_s", "complete_gap_s")
            ],
            sensitivity[3],
        ],
    )
    for tier in TIERS:
        file = f"runs_{tier}_32.csv"
        runs = read(OUT / file)
        add(
            tier + " run totals",
            file,
            "simulated",
            dict(
                n=len(runs),
                **{
                    k: sum(int(r[k]) for r in runs)
                    for k in (
                        "teleports",
                        "collisions",
                        "unfinished",
                        "never_inserted",
                        "signal_violations",
                        "short_all_red",
                    )
                },
            ),
        )
    ext = a.external()
    add(
        "RESCO cell count, actuation wins, max timing option, repair at half missed",
        "surface_32.csv",
        "simulated",
        [
            len(ext),
            sum(r["timed_minus_actuated_s"] > 0 for r in ext),
            max(r["timing_option_s"] for r in ext),
            [
                r["repair_option_s"]
                for r in ext
                if r["miss_pct"] == 50 and not r["forecast_error_pct"]
            ],
        ],
    )
    add(
        "Mean nominal to informed gain and original band holdout",
        "information.csv",
        "derived",
        [
            fmean(r[k] for r in info)
            for k in ("nominal_minus_informed_s", "band_holdout_0_s")
        ],
    )
    joint = [r for t in TIERS for r in joint_information.analyse(t)]
    verify("joint.csv", joint)
    add(
        "Exact band by imagery weight, lane/band/both fitted and held-out",
        "joint.csv",
        "derived",
        [
            [
                w,
                *[
                    round(
                        fmean(
                            r[k]
                            for r in joint
                            if r["imagery_weight"] == w and not r["error_pct"]
                        ),
                        6,
                    )
                    for k in joint[0]
                    if k.endswith("_s")
                ],
            ]
            for w in (0.25, 0.5, 0.75)
        ],
    )
    rows = read(OUT / "follow.csv")
    groups = follow.validate(rows, read(ROOT / "r2/runs_medium.csv"))
    summary = follow.report(groups)
    verify("follow_summary.csv", summary)
    add(
        "Override recovery counts (60 and 180 s), paired delay and interval",
        "follow_summary.csv",
        "simulated",
        [
            [
                r[k]
                for k in (
                    "arm",
                    "mode",
                    "reference",
                    "recovery_s_by420",
                    "recovery_180_s_by420",
                    "mean_delay_s",
                    "lo_s",
                    "hi_s",
                )
            ]
            for r in summary
        ],
    )
    service = read(OUT / "service.csv")
    # Check identity and raw fields offline without importing SUMO replay code.
    ref = {(r["seed"], r["mode"]): r for r in rows if r["arm"] == "max_pressure"}
    if len(ref) != 120 or len(service) != 120:
        raise ValueError("incomplete service replays")
    for row in service:
        source = ref.pop((row["seed"], row["mode"]), None)
        if source is None or any(row[k] != v for k, v in source.items()):
            raise ValueError("divergent service replay")
    modes = {
        m: [r for r in service if r["mode"] == m]
        for m in ("base", "random", "motorcycle", "corrected")
    }
    random = {r["seed"]: r for r in modes["random"]}

    def difference(k):
        return follow.paired(
            modes["motorcycle"], lambda r: int(r[k]) - int(random[r["seed"]][k])
        )

    add(
        "A/B 120 s spells by mode and longest red differences (motorcycle minus random)",
        "service.csv",
        "simulated",
        [
            {
                m: [sum(int(r[k]) for r in rr) for k in ("a_reach120", "b_reach120")]
                for m, rr in modes.items()
            },
            difference("a_longest_red_s"),
            difference("b_longest_red_s"),
        ],
    )
    topo = read(OUT / "gate_options.csv")
    add(
        "Junctions, blocked sets and sets permitting avoidance",
        "gate_options.csv",
        "derived",
        [
            len({r["signal"] for r in topo}),
            len(topo),
            sum(int(r["n_available"]) > 0 for r in topo),
        ],
    )
    for file, draws in (
        ("limited_gate.csv", range(1, 5)),
        ("gate_confirm.csv", range(5, 32)),
    ):
        add(
            "Inflow limits on draws " + str(draws),
            file,
            "simulated",
            gate_stats(read(OUT / file), draws),
        )
    coverage = read(OUT / "resco_coverage.csv")
    add(
        "RESCO native warning seconds by seed",
        "resco_coverage.csv",
        "simulated",
        {
            city: [int(r["warning_s"]) for r in coverage if r["city"] == city]
            for city in ("cologne3", "ingolstadt7")
        },
    )
    for file in ("utd19.csv", "utd19_zero.csv"):
        scored = [r for r in read(OUT / file) if int(r["windows"] or 0)]
        add(
            "Cities, test windows, persistence and adjusted MAE, adjusted wins",
            file,
            "derived",
            [
                len(scored),
                sum(int(r["windows"]) for r in scored),
                *[
                    fmean(float(r[k]) for r in scored)
                    for k in ("persistence_mae", "adjusted_mae")
                ],
                sum(
                    float(r["adjusted_mae"]) < float(r["persistence_mae"])
                    for r in scored
                ),
            ],
        )
    daily = json.loads((OUT / "forecast.json").read_text())["daily"]
    add(
        "Xuancheng historical and adjusted MAE, days improved",
        "forecast.json",
        "derived",
        [
            *[fmean(v[i] for v in daily.values()) for i in (0, 1)],
            sum(b < a for a, b in daily.values()),
        ],
    )
    partial_repair.verify()
    held = [r for r in read(OUT / "partial.csv") if r["mode"] == "held"]
    local = [r for r in held if r["study"] in TIERS]
    external = [r for r in held if r["study"] not in TIERS]
    if len(local) != 60 or len(external) != 40:
        raise ValueError("invalid upgrade comparison")

    def counts(lo, hi):
        return {"timing": sum(float(r[lo]) > 0 for r in local),
                "repair": sum(float(r[hi]) < 0 for r in local)}

    add("Matched held-out timing and repair menus, cap sensitivity and split checks",
        "partial.csv", "simulated", {
            "held": counts("difference_s", "difference_s"),
            "cap_300": counts("lo_300", "hi_300"),
            "cap_1200": counts("lo_1200", "hi_1200"),
            "full_both": sum(max(float(r["full_block1_s"]), float(r["full_block2_s"])) < 0
                             for r in local),
            "opposite": sum(float(r["block1_s"])*float(r["block2_s"]) < 0 for r in local),
            "external_timing": sum(int(r["splits_using_timing"]) for r in external),
            "external_max_absolute": max(abs(float(r[k])) for r in external
                                         for k in ("split_min", "split_max")),
        }, date="2026-12-31")
    contrasts, labels = review_timing.verify()
    volume = [r for r in contrasts if r[4]]
    add("Program changes, signed errors and value of observing the loss rate",
        "timing.csv", "simulated", {
            "pairs": len(volume),
            "changed": sum(r[5] > 0 for r in volume),
            "unchanged_mismatch": sum(r[5] == 0 and r[6] != 0 for r in volume),
            "by_magnitude_and_block": {
                str(e): [fmean(r[6] for r in volume if abs(r[4]) == e
                               and (b == 2 or r[3] // 16 == b)) for b in (0, 1, 2)]
                for e in (10, 20, 30)},
            "by_signed_error": {str(e): fmean(r[6] for r in volume if r[4] == e)
                                for e in review_timing.ERRORS},
            "label_value": {
                f"{arm}_{top}": [fmean(r[-1] for r in labels if (r[0], r[1], r[3])
                                       == (tier, arm, top)) for tier in TIERS]
                for arm in ("N", "W0") for top in (20, 50)},
        }, date="2026-12-31")
    panel, signed = review_signed_volume.verify()
    signs, totals = review_signed_volume.digest(panel)
    add("Matched opposite signs at fixed volume design, completion and paired bounds",
        "signed_summary.csv", "simulated", {
            "pilot": len(read(OUT / "signed_replay.csv")),
            "pooled": signed[:3],
            "block_means": [r["mean_s"] for r in signed
                            if r["group"].startswith("block_") and r["second"] == 30],
            "north_south": next(r for r in signed if r["group"] == "north_south"
                                and r["second"] == 30),
            "relative_to_W0": {"/".join(k): count for k, count in sorted(signs.items())},
            "totals": totals,
        }, date="2026-12-31")
    margin = json.loads((OUT.parent / "margin/summary.json").read_text(encoding="utf8"))
    choice = json.loads((OUT.parent / "margin/choice.json").read_text(encoding="utf8"))
    if margin != json.loads(json.dumps(analyse_margin.analyse())):
        raise ValueError("planning-factor summary mismatch")
    add("Planning factor chosen on development schedules and tested on new ones",
        "../margin/summary.json", "simulated", {
            "factor": choice["factor"], "count_error": choice["model"],
            "shared_error_only_s": choice["table"][0],
            "curve_s": margin["curve_s"], "arm_means_s": margin["arm_means_s"],
            "tests": [{k: t[k] for k in ("first", "second", "mean_s", "ci95_s", "sign_flip_p",
                                         "median_s", "open_trip_range_300s")}
                      for t in margin["tests"]],
        }, date="2027-01-01")
    faults = json.loads((OUT.parent / "open/summary.json").read_text(encoding="utf8"))
    if faults != json.loads(json.dumps(analyse_open.analyse())):
        raise ValueError("open-question summary mismatch")
    tests = faults["evaluation"]
    add("Detector outages, retuning, motorcycle share, police takeover and a second corridor",
        "../open/summary.json", "simulated", {
            "means_s": tests["means_s"],
            "tests": {q: {k: [t["mean_s"], *t["interval_s"], t["p_holm"]] for k, t in tests[q]["primary"].items()}
                      for q in "ADEFI"},
            "one_day_count": [tests["A"]["days"]["webster_days1 - webster_truth"][k] for k in ("mean_s", "interval_s")],
            "share_gap_s": {k: v["mean_s"] for k, v in faults["H"]["actuated_minus_max_pressure"].items()},
            "takeover_s": {k: {f: z["extra_delay"]["mean_s"] for f, z in v.items()} for k, v in faults["J"]["by_length"].items()},
            "second_corridor_s": {"planned": faults["L"]["means_s"], "lower_demand": faults["L_lower_demand"]["means_s"]},
        }, date="2027-01-02")
    return claims


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    fresh = ledger()
    path = PAPER / "information_claims.csv"
    if args.write:
        save(path, fresh)
    else:
        if fresh != read(path):
            raise ValueError("ledger mismatch")
        if set(
            re.findall(
                r"\bI\d\d\b", (PAPER / "information.tex").read_text(encoding="utf8")
            )
        ) != {r["claim_id"] for r in fresh}:
            raise ValueError("claim reference mismatch")
    print(len(fresh), "supplement records")
