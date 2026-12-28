"""Recompute all composition contrasts from committed per-run CSVs, without SUMO."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research/results/robustness/mix_confirmation"
PATTERNS = ("balanced", "to_centre")
ARMS = ("actuated", "max_pressure")
MIXES = (45, 69)
CASES = ("primary", "loss", "geometry", "joint", "no_timeout")
CITIES = ("cologne1", "ingolstadt1")
EVENTS = (
    "teleports",
    "collisions",
    "short_all_red",
    "signal_violations",
    "unfinished",
    "never_inserted",
)


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def inputs(name):
    with (OUT / name).open(newline="", encoding="utf8") as f:
        return list(csv.DictReader(f))


def index(rows, fields):
    keyed = {tuple(r[k] for k in fields): r for r in rows}
    require(len(keyed) == len(rows), "duplicate record")
    return keyed


def audit(rows, manifest, external):
    """Check every key, cohort, route digest and matched miss count before comparison."""
    routes = index(manifest, ("demand", "mix", "loss"))
    used = set()
    cohorts = {}
    routecheck = {}
    for r in rows + external:
        cohort = int(r["cohort"])
        require(
            cohort > 0
            and cohort
            == sum(int(r[k]) for k in ("finished", "unfinished", "never_inserted")),
            "bad accounting",
        )
        require(all(int(r[k]) >= 0 for k in EVENTS), "negative count")
        require(
            np.isfinite(float(r["mean_delay_s"])) and float(r["mean_delay_s"]) >= 0,
            "delay",
        )
        key = (r.get("pattern", r.get("city")), r["seed"])
        require(cohorts.setdefault(key, cohort) == cohort, "cohort differs")
        if "city" in r:
            verify = (*key, r["mix"])
            record = (r["routes_sha256"], r["motorcycles"], r["scheduled"])
            require(routecheck.setdefault(verify, record) == record, "external pairing")
            continue
        pattern, seed = key
        require(
            r["demand"] == f"{pattern}_02000/seed_{seed}"
            and int(r["level_veh_h"]) == 2000,
            "wrong demand",
        )
        require(
            r["setting"]
            == {"actuated": "actuated_g180_p5", "max_pressure": "max_pressure_i30"}[
                r["family"]
            ],
            "settings changed",
        )
        loss = "20" if r["scenario"] in ("loss", "joint") else "0"
        routekey = (r["demand"], r["mix"], loss)
        used.add(routekey)
        item = routes[routekey]
        require(item["sha256"] == r["routes_sha256"], "wrong route")
        identity = (item["itineraries"], item["scheduled"])
        require(routecheck.setdefault(key, identity) == identity, "paths differ")
        if r["scenario"] == "no_timeout":
            require(int(r["teleports"]) == 0, "unexpected teleport without timeout")
    require(used == set(routes), "unmatched route metadata")
    for (name, mix, loss), r in routes.items():
        require(r["hidden"] == routes[name, "45", loss]["hidden"], "hidden set size")
        require(r["motorcycles"] == routes[name, mix, "0"]["motorcycles"], "mix drift")
        require(
            int(routes[name, "45", loss]["motorcycles"])
            < int(routes[name, "69", loss]["motorcycles"]),
            "no increase",
        )
        require((int(r["hidden"]) > 0) == (loss == "20"), "mask missing")
    require(
        len(rows) == 704 and len(manifest) == 208 and len(external) == 160,
        "unexpected design size",
    )


def contrast(records):
    """Output one row per matched seed. Match before subtraction or resampling."""
    lookup = index(records, ("seed", "mix", "family"))
    seeds = sorted({int(r["seed"]) for r in records})
    data = []
    for seed in seeds:
        d = []
        for mix in MIXES:
            a, b = [
                float(lookup[str(seed), str(mix), arm]["mean_delay_s"]) for arm in ARMS
            ]
            d.append(a - b)
        data.append([*d, d[1] - d[0]])
    require(len(lookup) == len(seeds) * 4, "extra cell")
    return np.round(np.array(data), 6)


def bootstrap(matrix):
    require(matrix.shape == (40, 6), "expected 40 joint seed blocks")
    rng = np.random.Generator(np.random.PCG64(801137))
    draw = rng.integers(0, 40, size=(100000, 40))
    values = np.empty((100000, 6))
    for i in range(6):
        values[:, i] = matrix[draw, i].mean(axis=1)
    return np.quantile(values, [0.05 / 12, 1 - 0.05 / 12], axis=0)


def decide(low, high):
    if high[0] < 0 and low[1] > 0 and low[2] > 0:
        return "switch"
    return "relative shift only" if low[2] > 0 else "unconfirmed"


def summarize(rows, manifest, external, replay=None):
    audit(rows, manifest, external)
    variants = ["external"]
    if replay is not None:
        audit(rows, manifest, replay)
        key = ("city", "seed", "mix", "family")
        original = index(external, key)
        repeated = index(replay, key)
        require(original.keys() == repeated.keys(), "different replay keys")
        for k, r in repeated.items():
            require(
                all(
                    r[f] == original[k][f]
                    for f in ("routes_sha256", "cohort", "scheduled", "motorcycles")
                ),
                "different replay inputs",
            )
            require(int(r["teleports"]) == 0, "external replay teleport")
        external = external + [dict(x, scenario="external_no_timeout") for x in replay]
        variants.append("external_no_timeout")
    matrix = []
    contrasts = []
    screens = []
    blocks = []
    for label in (*PATTERNS, *CITIES):
        local = label in PATTERNS
        for variant in CASES if local else variants:
            subset = [
                r
                for r in (rows if local else external)
                if r.get("scenario", "external") == variant
                and r.get("pattern", r.get("city")) == label
            ]
            start = 92101 if local else 93101
            n = 40 if variant == "primary" else 12 if local else 20
            require(
                {int(r["seed"]) for r in subset} == set(range(start, start + n)),
                "wrong seeds",
            )
            values = contrast(subset)
            for seed, row in enumerate(values, start):
                blocks.append(
                    {
                        "site_or_pattern": label,
                        "case": variant,
                        "seed": seed,
                        "D45": row[0],
                        "D69": row[1],
                        "change": row[2],
                    }
                )
            if variant == "primary":
                matrix.append(values)
            if local:
                require(
                    not any(
                        int(r[k])
                        for r in subset
                        for k in ("short_all_red", "signal_violations", "collisions")
                    ),
                    "stop: invalid runs",
                )
            for size in [40, 12] if n == 40 else [n]:
                panel = [r for r in subset if int(r["seed"]) < start + size]
                v = values[:size]
                flags = {k: sum(int(r[k]) for r in panel) for k in EVENTS}
                invalid = any(
                    flags[k]
                    for k in ("short_all_red", "signal_violations", "collisions")
                ) or any(int(r.get("uncontrolled_warning", 0)) for r in panel)
                clean = [
                    i
                    for i in range(size)
                    if not any(
                        int(r["teleports"])
                        for r in panel
                        if int(r["seed"]) == start + i
                    )
                ]
                screens.append(
                    {
                        "site_or_pattern": label,
                        "case": variant,
                        "seeds": size,
                        "D45": round(v[:, 0].mean(), 5),
                        "D69": round(v[:, 1].mean(), 5),
                        "change": round(v[:, 2].mean(), 5),
                        "all_four_teleport_free": len(clean),
                        "subset_change": round(v[clean, 2].mean(), 5) if clean else "",
                        **flags,
                        "uncontrolled_warnings": sum(
                            int(r.get("uncontrolled_warning", 0)) for r in panel
                        ),
                        "diagnostic_only": int(invalid),
                    }
                )
    x = np.column_stack(matrix)
    low, high = bootstrap(x)
    for j, p in enumerate(PATTERNS):
        result = decide(low[j * 3 : j * 3 + 3], high[j * 3 : j * 3 + 3])
        for i, k in enumerate(("D45", "D69", "change")):
            col = 3 * j + i
            v = x[:, col]
            loo = (v.sum() - v) / 39
            contrasts.append(
                {
                    "pattern": p,
                    "contrast": k,
                    "estimate": round(v.mean(), 6),
                    "low": round(low[col], 6),
                    "high": round(high[col], 6),
                    "positive": int((v > 0).sum()),
                    "ties": int((v == 0).sum()),
                    "half1": round(v[:20].mean(), 6),
                    "half2": round(v[20:].mean(), 6),
                    "loo_low": round(loo.min(), 6),
                    "loo_high": round(loo.max(), 6),
                    "decision": result,
                }
            )
    return {"contrasts": contrasts, "screens": screens, "blocks": blocks}


def render():
    tables = summarize(
        inputs("runs.csv"),
        inputs("routes.csv"),
        inputs("external.csv"),
        inputs("external_no_timeout.csv"),
    )
    output = {}
    for name, rows in tables.items():
        stream = io.StringIO()
        writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        output[name + ".csv"] = stream.getvalue()
    fingerprints = {
        name: hashlib.sha256(
            (OUT / name).read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for name in (
            "plan.md",
            "runs.csv",
            "routes.csv",
            "external.csv",
            "external_no_timeout.csv",
        )
    }
    output["inputs.json"] = json.dumps(fingerprints, indent=2) + "\n"
    ledger = io.StringIO()
    w = csv.writer(ledger, lineterminator="\n")
    w.writerow(
        [
            "claim_id",
            "scope",
            "source",
            "sha256",
            "data_label",
            "script",
            "report_values",
        ]
    )
    for i, (label, name, records) in enumerate(
        [
            (
                "Frozen design",
                "plan.md",
                {"mapped": 704, "primary": 320, "additional": 384},
            ),
            ("Balanced paired estimates", "contrasts.csv", tables["contrasts"][:3]),
            ("Centre-bound paired estimates", "contrasts.csv", tables["contrasts"][3:]),
            (
                "Matched diagnostics",
                "screens.csv",
                [r for r in tables["screens"] if r["seeds"] == 12],
            ),
            (
                "External check",
                "screens.csv",
                [r for r in tables["screens"] if r["case"].startswith("external")],
            ),
            (
                "Primary diagnostics",
                "screens.csv",
                [r for r in tables["screens"] if r["seeds"] == 40],
            ),
        ],
        1,
    ):
        digest = (
            fingerprints[name]
            if name in fingerprints
            else hashlib.sha256(output[name].encode()).hexdigest()
        )
        w.writerow(
            [
                f"M{i:02d}",
                label,
                name,
                digest,
                "simulation / synthetic vehicle mix",
                "python scripts/analyse_mix_confirmation.py --check",
                json.dumps(records, separators=(",", ":")),
            ]
        )
    output["claims.csv"] = ledger.getvalue()
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    for name, content in render().items():
        path = OUT / name
        if options.check:
            require(path.read_text(encoding="utf8") == content, f"stale file {name}")
        else:
            path.write_text(content, encoding="utf8", newline="\n")
    print("Verified 704 Kathmandu and 320 external simulations")
