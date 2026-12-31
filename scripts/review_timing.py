"""Audit programmed Webster actions and matched delays. Offline default, no SUMO."""
import argparse
import csv
import hashlib
import io
import itertools
import json
from collections import Counter
from statistics import fmean

import numpy as np

from partial_repair import OUT, ROOT, RATES, corridor, read, require

TIERS = ("low", "medium", "high")
PATTERNS = ("balanced", "north_south", "to_centre")
SIGNALS = ("313286659", "durbar_marg", "31151322", "296319783")
GRID = list(itertools.product(PATTERNS, (1500, 2000, 2500), range(32)))
ERRORS = (-30, -20, -10, 10, 20, 30)
PLANS = ("N", "W0", *(f"W{e}" for e in ERRORS))
FILE = OUT / "timing.csv"


def plan_text(greens):
    return "|".join("/".join(map(str, g)) for g in greens)


def decode(raw):
    greens = tuple(tuple(map(int, stage.split("/"))) for stage in raw.split("|"))
    require(tuple(map(len, greens)) == (3, 4, 2, 4) and all(
        min(g) >= 6 and sum(g) + 5*len(g) <= 90 for g in greens
    ), "invalid green program")
    return greens


def reconstruct():
    """Only this optional step requires pinned KTDT, design files and libsumo."""
    import run_information as info
    from traffic_twin.experiments.controllers import controlled_links, stages_from_program
    from traffic_twin.experiments.webster import stage_flow_ratios, plan
    from traffic_twin.robustness import batch, backend

    study = batch.load_study("r1")
    timing = study.plan.signal_timing
    net, signals, _ = batch.network(study.plan.corridor)
    selection = json.loads((ROOT / "r1/selection.json").read_text())
    require(tuple(signals) == SIGNALS and (timing.min_green_s, timing.clearance_s) == (6, 5)
            and selection["families"]["webster"]["global"]["setting"] == "webster_s1200_m90"
            and study.frozen["webster"]["permitted_factor"] == 0.5, "controller changed")
    sim = backend.load_libsumo()
    sim.start(["sumo", "-n", str(batch.NET), "--no-step-log"])
    try:
        links = {s: controlled_links(sim, s) for s in SIGNALS}
    finally:
        sim.close()
    stages = {s: [state for state, _ in stages_from_program(net.tl_logics[s]["phases"])]
              for s in SIGNALS}

    def program(flow):
        groups = []
        for s in SIGNALS:
            y = stage_flow_ratios(links[s], stages[s], flow[s],
                                  saturation_flow=1200, permitted_factor=0.5)
            groups.append(plan(y, clearance_s=5, min_green_s=6, max_cycle_s=90).greens_s)
        return plan_text(groups)

    output = {}
    original = batch.design_shares(study)
    for tier in TIERS:
        volumes = info.volumes(tier)
        ratios = {(r["pattern"], int(r["level_veh_h"]), int(r["draw"])): float(r["volume_ratio"])
                  for r in read(ROOT / "r2" / f"draws_{tier}.csv")}
        for p, n, d in GRID:
            src = info.r2.CACHE / tier / f"{p}_{n:05d}" / f"d{d:02d}" / "ready.json"
            ready = json.loads(src.read_text())
            v = volumes[p, n, d]
            require(abs(v - ratios[p, n, d]) <= 0.00000051, "design volume changed")
            nominal = {s: {m: x*n for m, x in moves.items()} for s, moves in original[p].items()}
            design = {s: {(a, b): x*n*v for a, b, x in moves}
                      for s, moves in ready["flows"].items()}
            plans = {"N": program(nominal), "W0": program(design)}
            for e in ERRORS:
                plans[f"W{e}"] = program(info.forecast(design, abs(e), 1 if e > 0 else -1))
            digest = hashlib.sha256(json.dumps(ready["routes"], sort_keys=True).encode()).hexdigest()
            output[tier, p, n, d] = digest, plans
    return output


def changed(a, b):
    return sum(x != y for x, y in zip(a, b, strict=True))


def detector_value(data, block, timed, target, rates):
    """Compare the same two policies with and without the miss-probability label."""
    require(set(block) == {0, 1} and target in (0, 1), "expected two blocks")
    train, test = block != target, block == target
    # Use integer milliseconds for tie handling on the published run means.
    ref = data[timed][:, 0]
    excess = [np.rint(1000 * (data[f"A{q}"][:, 0]-ref)).astype(np.int64) for q in rates]
    use_actuation = [int(x[train].sum()) < 0 for x in excess]
    blind = sum(int(x[train].sum()) for x in excess) < 0
    # Each schedule is averaged over the selected nested masks.
    value = fmean((int(blind)-int(choose))*float(x[test].mean())
                  for x, choose in zip(excess, use_actuation, strict=True)) / 1000
    return ("A" if blind else timed, tuple(q for q, a in zip(rates, use_actuation) if a), value)


def calculate(source):
    table, comparisons, labels = [], [], []
    for tier in TIERS:
        data, block = corridor(tier)
        for timed, held, rates in itertools.product(("N", "W0"), (0, 1), (RATES, RATES[:3])):
            decision = detector_value(data, block, timed, held, rates)
            labels.append((tier, timed, held, max(rates), *decision))
        routes = {(r["pattern"], int(r["level_veh_h"]), int(r["draw"]), int(r["replicate"])):
                  (r["seed"], r["routes_sha256"]) for r in read(ROOT / "r2" / f"runs_{tier}.csv")
                  if r["arm"] == "webster_informed"}
        for j, (p, n, d) in enumerate(GRID):
            cached, text = source[tier, p, n, d]
            pair = dict(routes[p, n, d, r] for r in (0, 1))
            digest = hashlib.sha256(json.dumps(pair, sort_keys=True).encode()).hexdigest()
            require(digest == cached and len(pair) == 2, "unpaired design")
            plans = {a: decode(text[a]) for a in PLANS}
            row = dict(tier=tier, pattern=p, level_veh_h=n, draw=d, pair_sha256=digest, **text)
            for col, e in [("nominal", 0), *((f"e{x}", x) for x in ERRORS)]:
                arm = f"W{abs(e)}" if e else "N"
                plan = plans[f"W{e}" if e else "N"]
                count = changed(plan, plans["W0"])
                row[f"{col}_signals"] = count
                # Under-forecast for even draw + replicate. corridor() checks the signed source.
                reps = ((0, 1) if not e else ((d + int(e > 0)) % 2,))
                deltas = []
                for r in reps:
                    i = 2*j+r
                    delta = round(float(data[arm][i, 0]-data["W0"][i, 0]), 3)
                    require(count > 0 or delta == 0, "unchanged program changed delay")
                    comparisons.append((tier, p, n, d, e, count, delta))
                    deltas.append(delta)
                row[f"{col}_minus_w0_s"] = fmean(deltas)
            table.append(row)
    out = io.StringIO()
    writer = csv.DictWriter(out, table[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    return out.getvalue(), comparisons, labels


def report(rows, labels):
    for e in (0, 10, 20, 30):
        subset = [r for r in rows if abs(r[4]) == e]
        same = [r[-1] for r in subset if not r[-2]]
        print(f"W+/-{e} minus W0" if e else "N minus W0",
              "pairs", len(subset), "changed signals", sorted(Counter(
              r[-2] for r in subset).items()), "same-plan mismatches", sum(x != 0 for x in same))
        for names, k in [(TIERS, 0), (PATTERNS, 1), ((1500, 2000, 2500), 2)]:
            print([(name, round(fmean(r[-1] for r in subset if r[k] == name), 4)) for name in names])
        print("Pooled", round(fmean(r[-1] for r in subset), 4), "block means",
              [round(fmean(r[-1] for r in subset if r[3]//16 == b), 4) for b in (0, 1)])
        if e:
            print("Downward then upward",
                  [round(fmean(r[-1] for r in subset if r[4] == x), 4) for x in (-e, e)])
    for tier, timed, held, top, blind, use, saving in labels:
        print(tier, timed, "maximum miss %", top, "test block", held+1, "blind", blind, "actuate at", use,
              "gain", round(saving, 4))
    for timed, top in itertools.product(("N", "W0"), (20, 50)):
        print("Pooled gains", timed, "maximum miss %", top, [
            (tier, round(fmean(r[-1] for r in labels
                               if (r[0], r[1], r[3]) == (tier, timed, top)), 4))
            for tier in TIERS])


def verify(*, rebuild=False, write=False):
    if rebuild or write:
        source = reconstruct()
    else:
        source = {(r["tier"], r["pattern"], int(r["level_veh_h"]), int(r["draw"])):
                  (r["pair_sha256"], {k: r[k] for k in PLANS}) for r in read(FILE)}
    csv_text, contrasts, labels = calculate(source)
    if write:
        FILE.write_text(csv_text, encoding="utf8", newline="\n")
    require(FILE.read_text(encoding="utf8") == csv_text, "timing.csv changed")
    return contrasts, labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="also check cached design inputs")
    parser.add_argument("--write", action="store_true", help="regenerate from cached designs")
    args = parser.parse_args()
    report(*verify(rebuild=args.rebuild, write=args.write))
