"""Independent numerical cross-check of the paper. Run from the repository root."""
import csv
import hashlib
import json
import re
from collections import defaultdict
from itertools import combinations, product
from pathlib import Path

import numpy as np

RESULTS = Path("research/results")
PAPER = Path("research/paper")
SEEDS = list(range(201, 213))


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    data = path.read_bytes()
    if path.suffix == ".py":
        # Hash the tracked source with the LF convention in .gitattributes.
        # Keep simulation outputs and manifest checks byte-exact.
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def block(r):
    return r["pattern"], r["level_veh_h"], r["controller"]


def check(record, **expected):
    for field, value in expected.items():
        if not np.isclose(float(record[field]), value, atol=0.00000051, rtol=0):
            raise ValueError(f"{field}: expected {value}, got {record}")


def exact_p(delta):
    # Enumerate signs directly, independently of the study's subset-sum code.
    d = delta[delta != 0]
    if not len(d):
        return 1.0
    a = abs(d)
    ranks = np.array([1 + sum(a < x) + (sum(a == x) - 1) / 2 for x in a])
    signs = np.array(list(product([-1, 1], repeat=len(d))))
    return np.mean(abs(signs @ ranks) >= abs(np.sign(d) @ ranks))


def review():
    if not __debug__:
        raise RuntimeError("run without -O so all assertions are enabled")
    tex = (PAPER / "draft.tex").read_text(encoding="utf-8")
    ledger = rows(PAPER / "claims.csv")
    assert {r["claim_id"] for r in ledger} == set(re.findall(r"C[0-9]{3}", tex))
    for claim in ledger:
        assert digest(Path(claim["output_file"])) == claim["output_sha256"], claim["claim_id"]
    for stage in ("s8", "s9"):
        folder = RESULTS / stage
        manifest = json.loads((folder / "manifest.json").read_text())
        for name, expected in manifest["tables"].items():
            assert digest(folder / name) == expected, name

    raw = Path("data/sim_out/s8_sweep/runs.csv")
    assert digest(raw) == manifest["s8_sha256"]
    groups = defaultdict(dict)
    for r in rows(raw):
        groups[block(r)][int(r["seed"])] = r
    assert len(groups) == 75 and all(sorted(g) == SEEDS for g in groups.values())
    for r in rows(RESULTS / "s8/diagnostics.csv"):
        batch = groups[block(r)].values()
        for key in list(r)[4:]:
            check(r, **{key: sum(int(x[key]) for x in batch)})
        check(r, growing_seeds=sum(float(x["load_growth"]) > 1.25 for x in batch))

    def series(key, metric):
        return np.array([float(groups[key][seed][metric]) for seed in SEEDS])

    indices = np.random.default_rng(802).integers(12, size=(10000, 12))
    ranks = defaultdict(dict)
    for r in rows(RESULTS / "s8/summary.csv"):
        key = block(r)
        v = series(key, r["metric"])
        lo, hi = np.quantile(v[indices].mean(axis=1), [.025, .975])
        check(r, mean=v.mean(), low=lo, high=hi)
        if r["metric"] == "mean_delay_s":
            ranks[key[:2]][key[2]] = v.mean()
    for r in rows(RESULTS / "s8/stability.csv"):
        a, b = [ranks[r["pattern_"+i], r["level_"+i]] for i in "ab"]
        # All observed rankings are untied.
        assert len(set(a.values())) == len(set(b.values())) == 5
        discordant = sum((a[i] < a[j]) != (b[i] < b[j]) for i, j in combinations(a, 2))
        check(r, tau_b=1-discordant/5)

    families = defaultdict(list)
    for r in rows(RESULTS / "s8/comparisons.csv"):
        cell = r["pattern"], r["level_veh_h"]
        x, y = [series((*cell, r[k]), r["metric"]) for k in ("first", "second")]
        d = x-y
        p = exact_p(np.rint(d*1000))
        lo, hi = np.quantile(d[indices].mean(axis=1), [.025, .975])
        check(r, p=p, mean=d.mean(), low=lo, high=hi)
        families[cell].append((p, r))
    for family in families.values():
        assert len(family) == 40
        adjusted = 0
        for i, (p, r) in enumerate(sorted(family, key=lambda entry: entry[0])):
            adjusted = max(adjusted, min(1, p*(40-i)))
            check(r, p_holm=adjusted)

    pairs = defaultdict(dict)
    for r in rows(RESULTS / "s9/pairs.csv"):
        key, seed = block(r), int(r["seed"])
        pairs[key][seed] = r
        source = groups[key][seed]
        run = f"{key[2]}/{key[0]}_{int(key[1]):05}/seed_{seed:04}"
        off = json.loads((Path(".ktdt_cache/experiments/s9/disabled") / run / "metrics.json").read_text())
        assert off["routes_sha256"] == source["routes_sha256"] and off["metrics"]["teleports"] == 0
        for prefix, data in (("base_", source), ("off_", off["metrics"])):
            for field in ("mean_delay_s", "mean_queue_veh", "throughput_veh_h", "load_growth"):
                check(r, **{prefix+field: float(data[field])})
            check(r, **{prefix+"incomplete": int(data["cohort"])-int(data["finished"])})
    assert len(pairs) == 30 and all(sorted(g) == SEEDS for g in pairs.values())
    indices = np.random.default_rng(901).integers(12, size=(10000, 12))
    for r in rows(RESULTS / "s9/sensitivity.csv"):
        key = block(r)
        for field in ("mean_delay_s", "mean_queue_veh", "throughput_veh_h", "load_growth", "incomplete"):
            base, off = [np.array([float(pairs[key][s][p+field]) for s in SEEDS])
                         for p in ("base_", "off_")]
            check(r, **{"base_"+field: base.mean(), "off_"+field: off.mean(),
                        "delta_"+field: (off-base).mean()})
            if field == "mean_delay_s":
                lo, hi = np.quantile((off-base)[indices].mean(axis=1), [.025, .975])
                check(r, delta_low=lo, delta_high=hi)
        for p in ("base_", "off_"):
            cells = [k for k in pairs if k[:2] == key[:2]]
            values = np.array([[float(pairs[k][s][p+"mean_delay_s"]) for s in SEEDS] for k in cells])
            totals = values.sum(axis=1)
            omitted = totals[:, None]-values
            i = cells.index(key)
            check(r, **{p+"rank": 1+sum(totals < totals[i]),
                        p+"loo_first": sum(omitted[i] == omitted.min(axis=0))})
    print(f"Verified {len(ledger)} claim sources, 900 baseline runs and 360 paired reruns.")


if __name__ == "__main__":
    review()
