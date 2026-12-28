"""Post hoc review of KTDT controller choice. Python 3.11+ and NumPy only.

Run from a checkout or the author archive. No new tuning or simulation.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research/results/robustness"
OUT = ROOT / "research/paper/review"
ARMS = ("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal")
PATTERNS = ("balanced", "north_south", "to_centre")
CASES = [(p, n) for p in PATTERNS for n in (1500, 2000, 2500)]
TIERS = ("low", "medium", "high")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def values(r):
    n, done, pending, absent = (int(r[k]) for k in
                                ("cohort", "finished", "unfinished", "never_inserted"))
    check(n > 0 and n == done + pending + absent and min(done, pending, absent) >= 0,
          "invalid cohort")
    x = float(r["mean_delay_s"])
    check(np.isfinite(x) and x >= 0 and abs(x * 1000 - round(x * 1000)) < 1e-6,
          "invalid delay precision")
    check(int(r["short_all_red"]) == int(r["signal_violations"]) == 0, "signal check")
    return round(x * 1000), (pending + absent) / n


def frame(rows, tier, ref, arms):
    index = {}
    for r in rows:
        k = CASES.index((r["pattern"], int(r["level_veh_h"])))
        d, s, a = int(r["draw"]), int(r["replicate"]), r["arm"]
        seed = 601 + 64 * k + 2 * d + s
        check(0 <= d < 32 and s in (0, 1) and r["tier"] == tier and int(r["seed"]) == seed,
              "draw or seed mismatch")
        key = k, d, s, a
        check(a in arms and key not in index, "unexpected or repeated arm")
        token = r["routes_sha256"], int(r["cohort"])
        check(len(token[0]) == 64 and ref.setdefault(seed, token) == token, "unpaired inputs")
        index[key] = values(r)
    check(len(index) == 576 * len(arms), "incomplete draw panel")
    return index


def paired(index):
    # Two equal-weight replicate means per draw, including for the residual fractions.
    x = np.array([[[[index[k, d, s, a] for s in (0, 1)] for a in ARMS]
                   for d in range(32)] for k in range(9)]).mean(axis=3)
    return x[..., 0] / 1000, x[..., 1]


def risk(x):
    """Case-by-draw-by-arm seconds -> case means of within-draw regret."""
    return (x - x.min(axis=2, keepdims=True)).mean(axis=1)


def scores(x):
    best = x == x.min(axis=2, keepdims=True)
    wins = (best / best.sum(axis=2, keepdims=True)).sum(axis=(0, 1))
    return {"wins": wins, "mean_delay_s": x.mean(axis=(0, 1)),
            "max_regret_s": risk(x).max(axis=0)}


def selections(x, group):
    # Keep all co-winners. Held-out scores are never used to break a tie.
    for block, train, test in ((1, x[:, :16], x[:, 16:]), (2, x[:, 16:], x[:, :16])):
        held = scores(test)
        for rule, metric in scores(train).items():
            opt = metric.max() if rule == "wins" else metric.min()
            for i in np.flatnonzero(np.isclose(metric, opt, rtol=0, atol=1e-10)):
                yield dict(group, train=block, test=3-block, rule=rule, choice=ARMS[i],
                           train_score=round(float(opt), 6),
                           **{"held_" + k: round(float(v[i]), 6) for k, v in held.items()})


def worst_gap(lower, upper, a, b):
    """Exact maximum of M_a - M_b for independently bounded draw costs.

    Fix a candidate case k attaining the maximum for a. There, putting a
    high and everyone else low simultaneously maximises its case regret
    and its mean cost difference from b. Elsewhere make b's regret as
    small as possible. Taking max over k avoids assuming the two families
    have the same worst case. See the proof in the paper.
    """
    high_a = lower.copy()
    high_a[:, :, a] = upper[:, :, a]
    low_b = upper.copy()
    low_b[:, :, b] = lower[:, :, b]
    r = risk(high_a)
    return r[:, a] - np.maximum(r[:, b], risk(low_b)[:, b].max())


def bounds(x, incomplete, group):
    base = risk(x).max(axis=0)
    i = int(base.argmin())
    check((base == base[i]).sum() == 1, "unique baseline choice required")
    for h in (0, 300, 1200, 3600):
        upper = x + h * incomplete
        for j, arm in enumerate(ARMS):
            if j == i:
                continue
            gap = worst_gap(x, upper, i, j)
            k = int(gap.argmax())
            # Construct one joint witness. Both maxima must use this same panel.
            witness = upper.copy()
            witness[:, :, j] = x[:, :, j]
            witness[k] = x[k]
            witness[k, :, i] = upper[k, :, i]
            m = risk(witness).max(axis=0)
            check(abs(m[i] - m[j] - gap[k]) < 1e-9, "inconsistent witness")
            yield dict(group, cap_s=h, baseline=ARMS[i], rival=arm,
                       max_gap_s=round(float(gap[k]), 6), case=CASES[k][0],
                       veh_h=CASES[k][1], baseline_at_witness_s=round(float(m[i]), 6),
                       rival_at_witness_s=round(float(m[j]), 6))


def development(rows, selection):
    seeds = set(range(501, 507))
    cells = {(p, n, s) for p in PATTERNS for n in (1500, 2500, 3000) for s in seeds}
    by_family, pairs = {}, {}
    for r in rows:
        key = r["pattern"], int(r["level_veh_h"]), int(r["seed"])
        token = r["routes_sha256"], int(r["cohort"])
        tab = by_family.setdefault(r["family"], {}).setdefault(r["setting"], {})
        check(key not in tab and pairs.setdefault(key, token) == token, "development pairing")
        tab[key] = values(r)[0]
    check(len(rows) == 4698 and by_family.keys() == selection.keys(), "development roster")
    for family, table in by_family.items():
        check(all(set(v) == cells for v in table.values()), "development panel")
        original = selection[family]["global"]["setting"]
        for omit in (None, *sorted(seeds), 3000):
            totals = {name: sum(v for (_, n, s), v in runs.items() if omit not in (n, s))
                      for name, runs in table.items()}
            winners = sorted(k for k, v in totals.items() if v == min(totals.values()))
            if omit is None:
                check(winners == [original], "full development result differs")
            yield dict(family=family, candidates=len(table), omitted=omit or "none",
                       original=original, best="|".join(winners))


def confirmation(rows):
    settings = ("actuated_g180_p5", "max_pressure_i20", "max_pressure_i30")
    for pattern in PATTERNS:
        for level in (1000, 1500, 2000, 2500, 3000):
            tab, pairs = {}, {}
            for r in rows:
                if (r["pattern"], int(r["level_veh_h"])) != (pattern, level):
                    continue
                if r["setting"] not in settings:
                    continue
                seed = int(r["seed"])
                key = r["setting"], seed
                token = r["routes_sha256"], int(r["cohort"])
                check(key not in tab and pairs.setdefault(seed, token) == token, "confirmation pairing")
                tab[key] = values(r)[0], int(r["unfinished"]) + int(r["never_inserted"])
            check(len(tab) == 60 and set(pairs) == set(range(511, 531)), "confirmation panel")
            ms, missing = np.array([[tab[s, k] for k in pairs] for s in settings]).sum(axis=1).T
            yield dict(pattern=pattern, veh_h=level, cohort=sum(n for _, n in pairs.values()),
                       **{s+"_s": float(v)/20000 for s, v in zip(settings, ms)},
                       gap_20_s=float(ms[0]-ms[1])/20000, gap_30_s=float(ms[0]-ms[2])/20000,
                       **{s+"_incomplete": int(v) for s, v in zip(settings, missing)})


def audit():
    digests = {}

    def read(name):
        blob = (DATA / name).read_bytes().replace(b"\r\n", b"\n")
        digests[name] = hashlib.sha256(blob).hexdigest()
        if name.endswith(".json"):
            return json.loads(blob)
        return list(csv.DictReader(io.StringIO(blob.decode("utf8"))))

    out = {"tuning": list(development(read("r1/development.csv"),
                                      read("r1/selection.json")["families"])),
           "intervals": list(confirmation(read("r1/confirmation.csv"))),
           "held_out": [], "residual": [], "pooled": []}
    for tier in TIERS:
        ref = {}
        base = frame(read(f"r2/runs_{tier}.csv"), tier, ref, (*ARMS, "webster_informed"))
        for miss in (0, 10, 20):
            runs = base
            if miss:
                new = frame(read(f"r2_missed/runs_{miss}_{tier}.csv"), tier, ref, ARMS[2:4])
                runs = base | new
            x, f = paired(runs)
            group = dict(tier=tier, loss_pct=miss)
            out["held_out"].extend(selections(x, group))
            out["residual"].extend(bounds(x, f, group))
            for i, arm in enumerate(ARMS):
                out["pooled"].append(dict(group, arm=arm,
                    **{k: round(float(v[i]), 6) for k, v in scores(x).items()},
                    incomplete_fraction=round(float(f[:, :, i].mean()), 8)))
    return digests, out


def verify(write=False):
    hashes, tables = audit()
    outputs = {"selection_inputs.json": json.dumps(hashes, indent=2, sort_keys=True) + "\n"}
    for name, rows in tables.items():
        s = io.StringIO()
        writer = csv.DictWriter(s, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        outputs[name + ".csv"] = s.getvalue()
    for name, content in outputs.items():
        path = OUT / name
        if write:
            path.write_text(content, encoding="utf8", newline="\n")
        elif path.read_text(encoding="utf8") != content:
            raise ValueError("review output differs: " + name)
    print(len(hashes), "inputs verified,", sum(map(len, tables.values())), "selection records")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    verify(parser.parse_args().write)
