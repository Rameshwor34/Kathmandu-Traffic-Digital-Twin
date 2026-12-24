"""Recompute every R1 and R2 number in the paper from raw run tables (claims C036 on).

This is a second implementation: it does not import the analysis modules. By default it
compares the ledger rows with the recomputed values and file hashes. --write adds or
refreshes the rows.
"""
import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
R1, R2 = (ROOT / "research/results/robustness" / k for k in ("r1", "r2"))
LEDGER = ROOT / "research/paper/claims.csv"
PATTERNS = ("balanced", "north_south", "to_centre")
FIVE = ("fixed_time", "coordinated", "actuated", "max_pressure", "webster_nominal")
TIERS = ("low", "medium", "high")


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def signed_rank_p(d):
    """Exact two-sided p by listing all sign patterns of the mid-ranks."""
    d = d[d != 0]
    a = np.abs(d)
    ranks = np.array([(a < x).sum() + ((a == x).sum() + 1) / 2 for x in a])
    half = len(d) // 2
    sums = [((np.arange(2 ** len(r))[:, None] >> np.arange(len(r))) & 1) @ r
            for r in (ranks[:half], ranks[half:])]
    everything = np.add.outer(*sums).ravel()
    w = ranks[d > 0].sum()
    return min(1.0, 2 * float((everything <= min(w, ranks.sum() - w) + 1e-9).mean()))


def r1():
    rows = read(R1 / "confirmation.csv")
    delay = defaultdict(dict)
    for r in rows:
        for rule in r["rules"].split("+"):
            delay[rule, r["pattern"], int(r["level_veh_h"]), r["family"]][int(r["seed"])] = float(
                r["mean_delay_s"])

    def leader(rule, p, level):
        means = {k[3]: np.mean(list(v.values())) for k, v in delay.items() if k[:3] == (rule, p, level)}
        return min(means, key=means.get)

    tests = {}
    for p in PATTERNS:
        for level in (2500, 3000):
            a, m = (delay["global", p, level, f] for f in ("actuated", "max_pressure"))
            d = np.array([round(1000 * (a[s] - m[s])) for s in sorted(a)])
            tests[p, level] = (round(float(d.mean()) / 1000, 1), signed_rank_p(d))
    order, floor, adjusted = sorted(tests, key=lambda k: tests[k][1]), 0.0, {}
    for i, k in enumerate(order):
        floor = max(floor, min(1.0, (len(order) - i) * tests[k][1]))
        adjusted[k] = floor
    cells = [(p, level) for p in PATTERNS for level in (1000, 1500, 2000, 2500, 3000)]
    changed = [c for c in cells if leader("s8", *c) != leader("global", *c)]
    mp = [np.mean(list(delay["global", p, 2000, "max_pressure"].values()))
          - np.mean(list(delay["s8", p, 2000, "max_pressure"].values())) for p in PATTERNS]
    development = defaultdict(list)
    for r in read(R1 / "development.csv") + read(R1 / "plateau.csv"):
        development[r["setting"]].append(float(r["mean_delay_s"]))
    dev = {k: round(float(np.mean(v)), 1) for k, v in development.items()}
    chosen = json.loads((R1 / "selection.json").read_text(encoding="utf-8"))["families"]
    return dict(
        runs=[len(read(R1 / f"{n}.csv")) for n in ("development", "plateau", "confirmation")],
        differences=[tests[k][0] for k in tests], p_holm=[float(f"{adjusted[k]:.2g}") for k in tests],
        significant=sum(v < 0.05 for v in adjusted.values()), changed=len(changed),
        changed_2000=sum(c[1] == 2000 for c in changed), mp_cost_2000=[round(float(v), 1) for v in mp],
        settings=[chosen[f]["global"]["setting"] for f in chosen],
        plateau=[dev[k] for k in ("fixed_time_c170", "fixed_time_c200", "fixed_time_c240",
                                  "actuated_g180_p5", "actuated_g240_p5", "actuated_g300_p5")])


def r2():
    out = defaultdict(dict)
    z = 1.959963984540054
    for tier in TIERS:
        table = defaultdict(lambda: np.full((32, 2), np.nan))
        rows = read(R2 / f"runs_{tier}.csv")
        for r in rows:
            table[r["pattern"], int(r["level_veh_h"]), r["arm"]][int(r["draw"]), int(r["replicate"])] = float(
                r["mean_delay_s"])
        regrets, robust, cost, wins = defaultdict(dict), 0, [], {}
        for p in PATTERNS:
            for level in (1500, 2000, 2500):
                d = np.array([table[p, level, a].mean(axis=1) for a in FIVE])
                if np.isnan(d).any():
                    raise ValueError(f"missing runs in {tier} {p} {level}")
                hit = np.isclose(d, d.min(axis=0), atol=1e-9)
                share = (hit / hit.sum(axis=0)).mean(axis=1)
                best = float(share.max())
                low = (best + z * z / 64 - z * np.sqrt(best * (1 - best) / 32 + z * z / 4096)) / (1 + z * z / 32)
                robust += low >= 0.80
                for a, row in zip(FIVE, d - d.min(axis=0)):
                    regrets[a][p, level] = (float(row.mean()), float(np.percentile(row, 90)))
                wins[p, level] = dict(zip(FIVE, share.tolist()))
                cost.append(float((table[p, level, "webster_nominal"].mean(axis=1)
                                   - table[p, level, "webster_informed"].mean(axis=1)).mean()))
        out[tier] = dict(runs=len(rows), robust=int(robust), cost=[round(min(cost), 1), round(max(cost), 1)],
                         worst={a: round(max(v[0] for v in regrets[a].values()), 1) for a in FIVE},
                         regrets=regrets, wins=wins)
    return out


def r3():
    folder = R1.parent / "r3"
    mix = next(r for r in read(folder / "discharge.csv") if r["fleet"] == "mix")
    base = defaultdict(list)
    for r in read(R1 / "confirmation.csv"):
        if "global" in r["rules"].split("+") and int(r["seed"]) <= 520:
            base[r["pattern"], int(r["level_veh_h"]), r["family"]].append(float(r["mean_delay_s"]))
    cells, changed = [(p, level) for p in PATTERNS for level in (1500, 2000, 2500)], []
    for rate in (10, 20):
        new = defaultdict(list)
        for r in read(folder / f"runs_detect{rate}.csv"):
            new[r["pattern"], int(r["level_veh_h"])].append(float(r["mean_delay_s"]))
        lost = []
        for c in cells:
            means = {k[2]: np.mean(v) for k, v in base.items() if k[:2] == c}
            before = min(means, key=means.get)
            means["max_pressure"] = np.mean(new[c])
            if min(means, key=means.get) != before:
                lost.append(c[1])
        changed.append([len(lost), sorted(set(lost))])
    whole = []
    for name in ("step05", "widths"):
        new = defaultdict(list)
        for r in read(folder / f"runs_{name}.csv"):
            new[r["pattern"], int(r["level_veh_h"]), r["family"]].append(float(r["mean_delay_s"]))
        lead = [[min((k for k in d if k[:2] == c), key=lambda k: np.mean(d[k]))[2] for c in cells] for d in (base, new)]
        share = [100 * (np.mean(v) / np.mean(base[k]) - 1) for k, v in new.items()]
        whole.append([[f"{c[0]} {c[1]}" for c, x, y in zip(cells, *lead) if x != y],
                      [round(float(min(share)), 1), round(float(max(share)), 1)]])
    sharing = defaultdict(lambda: [0, 0])
    for r in read(folder / "runs_choose.csv"):
        sharing[r["sharing"]][0] += int(r["collisions"])
        sharing[r["sharing"]][1] += int(r["cohort"])
    probe = defaultdict(list)
    for r in read(folder / "sublane_diagnosis.csv"):
        probe[r["variant"]].append(float(r["mean_delay_s"]))
    blind = {}
    for rate in (10, 20, 40):
        new = {k: [v] for k, v in ((k, np.mean(v)) for k, v in base.items())}
        for kind in ("detect", "actuated"):
            runs = defaultdict(list)
            for r in read(folder / f"runs_{kind}{rate}.csv"):
                runs[r["pattern"], int(r["level_veh_h"]), r["family"]].append(float(r["mean_delay_s"]))
            new.update({k: [np.mean(v)] for k, v in runs.items()})
        lead = [[min((k for k in d if k[:2] == c), key=lambda k: np.mean(d[k]))[2] for c in cells] for d in (base, new)]
        blind[rate] = [sum(x != y for x, y in zip(*lead)), round(float(
            new["to_centre", 2500, "actuated"][0] - new["to_centre", 2500, "max_pressure"][0]), 1)]
    cause = [round(float(np.mean(probe[k]))) for k in ("resolution_only", "narrow_bus_truck", "copy_resolution_only")]
    return ([float(mix["startup_lost_time_s"]), int(mix["saturation_flow_veh_h"])], changed, whole,
            list(sharing.values()), cause, list(blind.values()))


def behind(source):
    """Leader against the next controller in each case: how many 95% paired seed intervals exclude zero (post hoc)."""
    delay = defaultdict(dict)
    for r in read(R1.parent / f"r3/runs_{source}.csv"):
        delay[r["pattern"], r["level_veh_h"], r["family"]][r["seed"]] = float(r["mean_delay_s"])
    picks, clear = np.random.default_rng(704).integers(10, size=(10000, 10)), 0
    for case in sorted({k[:2] for k in delay}):
        first, second = sorted((k for k in delay if k[:2] == case), key=lambda k: np.mean(list(delay[k].values())))[:2]
        gap = np.array([delay[first][s] - delay[second][s] for s in sorted(delay[first])])
        clear += bool(np.percentile(gap[picks].mean(axis=1), 97.5) < 0)
    return clear


def recount(source="retuned"):
    """Lane-count copy with retuned settings against R1: new leaders, delay ratio range, runs with a collision."""
    old, new = defaultdict(list), defaultdict(list)
    for r in read(R1 / "confirmation.csv"):
        if "global" in r["rules"].split("+") and int(r["seed"]) <= 520 and r["level_veh_h"] in ("1500", "2000", "2500"):
            old[r["pattern"], r["level_veh_h"], r["family"]].append(float(r["mean_delay_s"]))
    rows = read(R1.parent / f"r3/runs_{source}.csv")
    for r in rows:
        new[r["pattern"], r["level_veh_h"], r["family"]].append(float(r["mean_delay_s"]))
    cases, changed = sorted({k[:2] for k in new}), []
    for c in cases:
        lead = [min((k for k in d if k[:2] == c), key=lambda k: np.mean(d[k]))[2] for d in (old, new)]
        if lead[0] != lead[1]:
            changed.append(f"{c[0]} {c[1]} {lead[1]}")
    ratio = [np.mean(new[k]) / np.mean(old[k]) for k in new if k[2] in ("actuated", "max_pressure")]
    return [changed, [round(float(min(ratio)), 1), round(float(max(ratio)), 1)],
            sum(int(r["collisions"]) > 0 for r in rows)]


def capacity():
    ratio = [float(r["model_pcu_h"]) / float(r["measured_law_pcu_h"])
             for r in read(ROOT / "research/evidence/capacity_check.csv")]
    return [round(min(ratio), 2), round(max(ratio), 2), sum(v > 1.5 for v in ratio), len(ratio)]


def missed():
    """Largest mean regret of actuated and max-pressure when both miss the same vehicles, by tier."""
    out = {}
    for rate in (10, 20):
        worst = []
        for tier in ("low", "medium", "high"):
            table = defaultdict(list)
            for path, keep in ((R2 / f"runs_{tier}.csv", ("fixed_time", "coordinated", "webster_nominal")),
                               (R2.parent / f"r2_missed/runs_{rate}_{tier}.csv", ("actuated", "max_pressure"))):
                for r in read(path):
                    if r["arm"] in keep:
                        table[r["pattern"], r["level_veh_h"], int(r["draw"]), r["arm"]].append(float(r["mean_delay_s"]))
            lost = defaultdict(list)
            for (p, level, d, arm), v in table.items():
                best = min(np.mean(table[p, level, d, a]) for a in FIVE)
                lost[arm, p, level].append(np.mean(v) - best)
            top = {a: max(np.mean(v) for k, v in lost.items() if k[0] == a) for a in FIVE}
            worst.append([round(float(top["actuated"]), 1), round(float(top["max_pressure"]), 1),
                          min(top, key=top.get)])
        out[rate] = worst
    return out


def imagery_regret():
    """Per tier on the imagery network: runs, runs with a collision, worst mean regret of three arms, the arm with the
    smallest, and cases of nine led by actuated control in at least 31 of 32 draws (the robustness criterion)."""
    out = []
    for tier in TIERS:
        rows, table, lost = read(R2.parent / f"r3_regret/runs_{tier}.csv"), defaultdict(list), defaultdict(list)
        for r in rows:
            table[r["pattern"], r["level_veh_h"], r["draw"], r["arm"]].append(float(r["mean_delay_s"]))
        for (p, level, d, arm), v in table.items():
            if len(v) != 2:
                raise ValueError(f"{tier} {p} {level} draw {d} {arm} has {len(v)} runs")
            lost[arm, p, level].append(np.mean(v) - min(np.mean(table[p, level, d, a]) for a in FIVE))
        top = {a: max(np.mean(v) for k, v in lost.items() if k[0] == a) for a in FIVE}
        firm = sum(int(sum(x < 1e-9 for x in v)) >= 31 for k, v in lost.items() if k[0] == "actuated")
        out.append([len(rows), sum(int(r["collisions"]) > 0 for r in rows),
                    *(round(float(top[a]), 1) for a in ("actuated", "max_pressure", "webster_nominal")),
                    min(top, key=top.get), firm])
    return out


def claims():
    a, b = r1(), r2()
    (discharge, detection, whole, sharing, cause, blind), r3_folder = r3(), R1.parent / "r3"
    case = ("to_centre", 2000)
    high = b["high"]
    conf, dev, sel, plat = (R1 / n for n in ("confirmation.csv", "development.csv", "selection.json",
                                             "plateau.csv"))
    runs = {t: R2 / f"runs_{t}.csv" for t in TIERS}
    s1, s2 = "511-530", "601-1176"
    rows = [
        ("R1 development, plateau and confirmation run counts", dev, a["runs"], "501-530"),
        ("Retuned settings by family", sel, a["settings"], "501-506"),
        ("Development mean delay at and beyond the accepted range edges", plat, a["plateau"], "501-506"),
        ("Actuated minus max-pressure after retuning, by pattern then 2500 and 3000", conf, a["differences"], s1),
        ("Holm-adjusted exact p for the six primary tests", conf, a["p_holm"], s1),
        ("Primary tests with adjusted p below 0.05", conf, a["significant"], s1),
        ("Conditions of 15 whose leader changes from S8 to retuned settings", conf, a["changed"], s1),
        ("Of those changes, how many are at 2000 veh/h", conf, a["changed_2000"], s1),
        ("Delay added to max-pressure at 2000 veh/h by retuning, by pattern", conf, a["mp_cost_2000"], s1),
        *[(f"R2 {t} tier: runs and cases of nine with a robust leader", runs[t],
           [b[t]["runs"], b[t]["robust"]], s2) for t in TIERS],
        *[(f"R2 {t} tier: largest mean regret for actuated, max-pressure, Webster nominal", runs[t],
           [b[t]["worst"][k] for k in ("actuated", "max_pressure", "webster_nominal")], s2) for t in TIERS],
        ("To centre 2000, high tier: max-pressure share of wins", runs["high"],
         high["wins"][case]["max_pressure"], s2),
        ("To centre 2000, high tier: mean and 90th percentile regret, max-pressure then actuated", runs["high"],
         [round(v, 1) for k in ("max_pressure", "actuated") for v in high["regrets"][k][case]], s2),
        *[(f"R2 {t} tier: smallest and largest mean cost of nominal Webster planning", runs[t],
           b[t]["cost"], s2) for t in TIERS],
        ("SUMO start-up lost time (s) and saturation flow (veh/h/lane) for the assumed mix",
         r3_folder / "discharge.csv", discharge, "701-705"),
        ("Leader changes of nine and their demand levels when max-pressure misses 10% of vehicles",
         r3_folder / "runs_detect10.csv", detection[0], "511-520"),
        ("Leader changes of nine and their demand levels when max-pressure misses 20% of vehicles",
         r3_folder / "runs_detect20.csv", detection[1], "511-520"),
        ("0.5 s steps: cases of nine with a new leader, and smallest and largest delay change (%) over arms and cases",
         r3_folder / "runs_step05.csv", whole[0], "511-520"),
        ("Lane widths of 3.0 to 3.5 m: cases with a new leader, and range of delay change (%)",
         r3_folder / "runs_widths.csv", whole[1], "511-520"),
        ("Lane sharing on the width copy at 1500 veh/h: collision count and trips, by setting from most to least free",
         r3_folder / "runs_choose.csv", sharing, "501-506"),
        ("Sublane mean delay (s): as built, with buses and trucks 2.2 m wide, and on the width copy",
         r3_folder / "sublane_diagnosis.csv", cause, "511-513"),
        *[(f"Both controllers miss the same {rate}%: leader changes of nine, and actuated minus max-pressure (s)"
           " to centre at 2500", r3_folder / f"runs_actuated{rate}.csv", v, "511-520")
          for rate, v in zip((10, 20, 40), blind)],
        *[(f"Both controllers miss {rate}%: largest mean regret of actuated and max-pressure, and the arm with the"
           " smallest, by tier", R2.parent / f"r2_missed/runs_{rate}_medium.csv", v, s2)
          for rate, v in missed().items()],
        ("Modelled over measured-law junction capacity: smallest, largest and number of approaches above 1.5",
         ROOT / "research/evidence/capacity_check.csv", capacity(), "none"),
        ("Lane-count copy, retuned: new leaders, delay ratio range for actuated and max-pressure, runs with a collision",
         R1.parent / "r3/runs_retuned.csv", recount(), "511-520"),
        ("Lane-count copy with turns apart: new leaders, delay ratio range for actuated and max-pressure, runs with a"
         " collision", R1.parent / "r3/runs_apart.csv", recount("apart"), "511-520"),
        ("The same copy after widening the setting ranges: new leaders, delay ratio range, runs with a collision",
         R1.parent / "r3/runs_wide.csv", recount("wide"), "511-520"),
        ("Network read from satellite imagery: new leaders, delay ratio range, runs with a collision, cases with a clear"
         " gap to the runner-up", R1.parent / "r3/runs_imagery.csv", [*recount("imagery"), behind("imagery")], "511-520"),
        ("Regret on the imagery network, by tier: runs, runs with a collision, largest mean regret of actuated, max-pressure"
         " and Webster nominal, the arm with the smallest, and cases with a robust leader", R2.parent / "r3_regret/runs_medium.csv", imagery_regret(), s2),
    ]
    label = "simulated, synthetic demand"
    return [dict(claim_id=f"C{36 + i:03d}", claim=text, section=5,
                 data_label=label, script="python scripts/review_robustness.py",
                 output_file=path.relative_to(ROOT).as_posix(),
                 output_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), value=json.dumps(value),
                 seeds=seeds, verified_by="Independent recomputation from run tables",
                 verified_on="2026-12-24" if i >= 35 else "2026-12-22")
            for i, (text, path, value, seeds) in enumerate(rows)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    fresh, ledger = claims(), read(LEDGER)
    if args.write:
        stream = io.StringIO()
        old = LEDGER.read_text(encoding="utf-8").splitlines(keepends=True)
        keep = [line for line in old if not (line[:1] == "C" and line[1:4].isdigit() and int(line[1:4]) > 35)]
        writer = csv.DictWriter(stream, list(ledger[0]), lineterminator="\n")
        writer.writerows(fresh)
        LEDGER.write_text("".join(keep) + stream.getvalue(), encoding="utf-8", newline="\n")
    else:
        stored = [r for r in ledger if int(r["claim_id"][1:]) > 35]
        if [{k: str(v) for k, v in r.items()} for r in fresh] != stored:
            raise ValueError("the ledger differs from the recomputed claims")
    for r in fresh:
        print(r["claim_id"], r["claim"], r["value"])


if __name__ == "__main__":
    main()
