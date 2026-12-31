"""Rebuild the mapped R2 comparisons without the study's analysis modules.

Compare a shared completion to separate best/worst scores, and compare regret
to choosing by mean delay. Post hoc diagnostics, using only the author archive.
"""
import argparse
import csv
import io
from itertools import product
from math import comb
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "research"
DATA = ROOT / "results/robustness"
OUT = ROOT / "paper/review"
ARMS = ("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal")
CASES = list(product(("balanced", "north_south", "to_centre"), (1500, 2000, 2500)))


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def grid(tier, missed):
    # Keep the two run denominators distinct until forming each draw.
    rows = read(DATA / f"r2/runs_{tier}.csv")
    basic = {(r["seed"], r["arm"]): r for r in rows}
    require(len(rows) == len(basic) == 3456, "R2 coverage")
    if missed:
        extra = read(DATA / f"r2_missed/runs_{missed}_{tier}.csv")
        require(len(extra) == len({(r["seed"], r["arm"]) for r in extra}) == 1152, "sensor coverage")
        for r in extra:
            k = r["seed"], r["arm"]
            require(k[1] in ARMS[2:4] and all(r[f] == basic[k][f] for f in
                    ("tier", "pattern", "level_veh_h", "draw", "replicate", "routes_sha256", "cohort")),
                    "replacement pairing")
            basic[k] = r
    data = np.zeros((9, 32, 2, len(ARMS), 2))
    for i, d, rep in np.ndindex(data.shape[:3]):
        seed = str(601 + 64*i + 2*d + rep)
        for j, arm in enumerate(ARMS):
            r = basic[seed, arm]
            require((r["pattern"], int(r["level_veh_h"])) == CASES[i] and r["tier"] == tier
                    and (int(r["draw"]), int(r["replicate"])) == (d, rep), "assignment")
            require(all(r[f] == basic[seed, ARMS[0]][f] for f in ("routes_sha256", "cohort")), "pair")
            n = int(r["cohort"])
            pending = int(r["never_inserted"]) + int(r["unfinished"])
            require(0 <= pending <= n and n - pending == int(r["finished"]), "incomplete")
            data[i, d, rep, j] = float(r["mean_delay_s"]), pending / n
    require(np.isfinite(data).all() and data.min() >= 0, "invalid input")
    return data.mean(axis=2)


def risk(x):
    return (x - x.min(axis=-1, keepdims=True)).mean(axis=1).max(axis=0)


def gaps(low, high, a):
    """Construct the attaining panels directly for each candidate worst case."""
    alone = low.copy()
    alone[..., a] = high[..., a]
    peak = risk(alone)[a]
    result = {}
    for b in range(low.shape[-1]):
        if a == b:
            continue
        other = high.copy()
        other[..., b] = low[..., b]
        separate = peak - risk(other)[b]
        common = -np.inf
        for k in range(len(low)):
            joint = other.copy()
            joint[k] = alone[k]
            scores = risk(joint)
            common = max(common, scores[a] - scores[b])
        require(common <= separate + 1e-10, "marginal upper bound")
        result[b] = common, separate
    return result


def score(row, x, f, ledger):
    a = int(risk(x).argmin())
    require((risk(x) == risk(x)[a]).sum() == 1, "tied minimisers")
    for h in (0, 300, 1200, 3600):
        all_gaps = gaps(x, x + h*f, a)
        shared, separate = np.max(list(all_gaps.values()), axis=0)
        if row["block"] == 0:
            for b, (g, _) in all_gaps.items():
                key = row["tier"], row["loss_pct"], h, ARMS[a], ARMS[b]
                require(abs(g-ledger.pop(key)) <= 5.01e-7, "pairwise ledger mismatch")
        yield dict(**row, cap_s=h, selected=ARMS[a], common_s=round(shared, 6),
                   separate_s=round(separate, 6), tighter_s=round(separate-shared, 6),
                   common_strict=int(shared < 0), separate_strict=int(separate < 0))


def signs():
    """Post hoc sign tests on R1 matched seeds. Holm over the six primary cells."""
    trials = [r for r in read(DATA / "r1/confirmation.csv") if "global" in r["rules"].split("+")
              and r["family"] in ARMS[2:4] and int(r["level_veh_h"]) in (2500, 3000)]
    require(len(trials) == 240, "R1 coverage")
    results = []
    for pattern, level in product(("balanced", "north_south", "to_centre"), (2500, 3000)):
        cell = {(int(r["seed"]), r["family"]): r for r in trials
                if r["pattern"] == pattern and int(r["level_veh_h"]) == level}
        diff = []
        for seed in range(511, 531):
            a, b = (cell[seed, arm] for arm in ARMS[2:4])
            require(a["routes_sha256"] == b["routes_sha256"] and a["cohort"] == b["cohort"],
                    "R1 route pairing")
            diff.append(float(a["mean_delay_s"])-float(b["mean_delay_s"]))
        lower, upper = sum(v < 0 for v in diff), sum(v > 0 for v in diff)
        n = lower + upper
        tail = sum(comb(n, i) for i in range(min(lower, upper)+1)) / 2**n
        results.append(dict(pattern=pattern, level=level, lower=lower, higher=upper,
                            tied=len(diff)-n, raw_p=min(1., 2*tail)))
    adj = 0.
    for i, r in enumerate(sorted(results, key=lambda r: r["raw_p"])):
        adj = min(1., max(adj, (len(results)-i)*r["raw_p"]))
        r["holm_p"] = adj
    return results


def generate():
    ledger = {(r["tier"], int(r["loss_pct"]), int(r["cap_s"]), r["baseline"], r["rival"]):
              float(r["max_gap_s"]) for r in read(OUT / "residual.csv")}
    require(len(ledger) == 144, "ledger coverage")
    bounds, controls = [], []
    for tier, q in product(("low", "medium", "high"), (0, 10, 20)):
        x, f = grid(tier, q).transpose(3, 0, 1, 2)
        slices = [slice(None), slice(0, 16), slice(16, 32)]
        for block, ids in enumerate(slices):
            row = dict(tier=tier, loss_pct=q, block=block)
            bounds.extend(score(row, x[:, ids], f[:, ids], ledger))
            if not block:
                continue
            train, test = x[:, ids], x[:, slices[3-block]]
            avg = train.mean(axis=(0, 1))
            regret = risk(train)
            require((avg == avg.min()).sum() == 1, "tied mean")
            m, a = int(avg.argmin()), int(regret.argmin())
            held = risk(test)
            delay = test.mean(axis=(0, 1))
            controls.append(dict(**row, mean_choice=ARMS[m], regret_choice=ARMS[a],
                                 held_regret_by_mean_s=round(held[m], 6),
                                 held_regret_by_regret_s=round(held[a], 6),
                                 held_delay_by_mean_s=round(delay[m], 6),
                                 held_delay_by_regret_s=round(delay[a], 6)))
    require(not ledger, "unverified pair")
    return {"separation.csv": bounds, "mean_control.csv": controls, "signs.csv": signs()}


def verify(write=False):
    for file, rows in generate().items():
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        if write:
            (OUT/file).write_text(output.getvalue(), encoding="utf8", newline="\n")
        require(output.getvalue() == (OUT/file).read_text(encoding="utf8"), file)
    print("Verified 144 pairwise gaps, 108 envelope comparisons, 18 held-out controls and six sign tests.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    verify(parser.parse_args().write)
