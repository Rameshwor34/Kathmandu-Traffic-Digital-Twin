"""Open questions A, D, E, F, H, I, J and M on new schedules. See open/plan.md.

develop   choose detector-loss settings (D) and the green factor (I) on development schedules
choose    write choice.json from the development table (no simulation)
evaluate  every arm of A, D, E, F, I and M on the same 288 evaluation schedules
mix       the motorcycle-share curve (H)
officer   police takeover by length (J)
"""
import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import random
import re
import statistics
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import open_controllers as oc
import run_margin as rm
from margin_model import error_model
from run_r2 import DEFAULT_MIX, NET, batch, dr, find_gateways, generate_demand, parse_sumo_net, st, text, write_routes
from traffic_twin.robustness import backend

OUT = rm.OUT.parent / "open"
CACHE = batch.CACHE / "open"
STAGES = {"open_dev": dict(blocks=1, size=8, design=270401, first=282001),
          "open_eval": dict(blocks=2, size=8, design=270501, first=283001)}
TARGET = "31151322"
CLASSES = tuple(DEFAULT_MIX)
ACTUATED_GRID = [(g, p) for g in (60, 120, 180) for p in (4, 5, 6, 8)]
PRESSURE_GRID = (10, 15, 20, 30, 45)
FACTORS = (1.0, 1.5, 2.0, 3.0)
LOSSES = (20, 40)
DAYS = (1, 2, 3, 5)
MIXES = (0.15, 0.30, 0.45, 0.60, 0.75, 0.90)
TAKEOVERS, TAKEOVER_START = (300, 600, 1200), 900
SEEN = " ".join(CLASSES)


def vehicles(path):
    """Identifier, class and departure of every scheduled vehicle."""
    return [(v.get("id"), v.get("type"), float(v.get("depart"))) for v in ET.parse(path).getroot().iter("vehicle")]


def hidden_set(rows, mode, seed):
    """Vehicles no detector sees. Motorcycle loss hides the same expected number of vehicles."""
    kind, _, rate = mode.partition("_")
    rate = int(rate) / 100
    if kind == "random":
        return {v for v, _, _ in rows if oc.fraction(seed, v) < rate}
    share = sum(k == "motorcycle" for _, k, _ in rows) / len(rows)
    return {v for v, k, _ in rows if k == "motorcycle" and oc.fraction(seed, v) < min(1, rate / share)}


def with_twins(source, hidden):
    """Add a twin of every type and give it to the hidden vehicles."""
    source = re.sub(r'( *)(<vType id="(\w+)"[^>]*/>)', lambda m: m[0] + "\n" + m[1] + m[2].replace(
        f'id="{m[3]}"', f'id="{m[3]}_unseen"'), source)

    def mark(match):
        name = re.search(r' id="([^"]+)"', match[0])[1]
        return re.sub(r' type="(\w+)"', r' type="\1_unseen"', match[0]) if name in hidden else match[0]
    return re.sub(r"<vehicle [^>]*>", mark, source)


def by_class(rows, folder):
    """Cohort size and summed delay per class, with the runner's rule for unserved vehicles."""
    lost = {}
    with gzip.open(folder / "tripinfo.xml.gz") as f:
        for t in ET.parse(f).getroot().iter("tripinfo"):
            lost[t.get("id")] = float(t.get("timeLoss")) + float(t.get("departDelay"))
    n, total = dict.fromkeys(CLASSES, 0), dict.fromkeys(CLASSES, 0.0)
    for v, kind, depart in rows:
        if 600 <= depart < 2400:
            n[kind] += 1
            total[kind] += lost.get(v, 3600 - depart)
    return {**{f"n_{k}": n[k] for k in CLASSES}, **{f"delay_{k}": round(total[k], 1) for k in CLASSES}}


def lengths():
    net = batch.network(batch.load_study("r1").plan.corridor)[0]
    return {e: net.edges[e].length for e in net.edges}


def build(job, queue_log):
    """The controller factory for this job's arm."""
    arm = job["arm"]
    original = batch.make_controller

    def make(kind, parameters, context):
        p = {**parameters, **arm.get("extra", {})}
        if arm["kind"] == "second":
            control = oc.SecondPressure({**p, "lengths": lengths()}, context)
        elif arm["kind"] == "forecast":
            control = oc.ForecastActuated(p, context)
        elif kind == "max_pressure" and ("hidden" in p or "outage" in p):
            control = oc.HiddenPressure(p, context)
        elif kind == "actuated" and "outage" in p:
            control = oc.OutageActuated(p, context)
        elif kind == "actuated" and "hidden" in p:
            control = oc.PartialActuated(p, context)
        else:
            control = original(kind, parameters, context)
        if "officer" in arm:
            edges = sorted({e for x in context.approaches.values() for e in x})
            control = oc.Officer(control, TARGET, edges, TAKEOVER_START, TAKEOVER_START + arm["officer"])
            queue_log.append(control)
        return control
    return make


def simulate(task):
    """One run. Only the metrics are kept on disk."""
    job, head = task
    folder = Path(job["folder"])
    old = batch.stored(job)
    if old:
        return {**head, **old}
    source = Path(job["routes"])
    if batch.sha(source) != head["routes_sha256"]:
        raise ValueError("changed route")
    rows, arm, log = vehicles(source), job["arm"], []
    folder.mkdir(parents=True, exist_ok=True)
    job = dict(job, arm=dict(arm, extra=dict(arm.get("extra", {}))))
    extra = job["arm"]["extra"]
    if "loss" in arm:
        kind, _, rate = arm["loss"].partition("_")
        if kind == "outage":
            hidden = set()
            extra.update(outage=int(rate) / 100, seed=head["seed"])
        else:
            hidden = hidden_set(rows, arm["loss"], head["seed"])
            extra.update(hidden=hidden)
        if job["family"] == "actuated":
            extra["seen"] = SEEN
            job["routes"] = folder / "routes.rou.xml"
            job["routes"].write_text(with_twins(source.read_text(encoding="utf8"), hidden), encoding="utf8")
    original = batch.make_controller
    batch.make_controller = build(job, log)
    try:
        row = batch.execute(job)
    finally:
        batch.make_controller = original
    made = {k: row[k] for k in rm.KEEP}
    made.update(by_class(rows, folder))
    if log:
        made["queue"] = log[0].queue
    for path in folder.iterdir():
        os.remove(path)
    (folder / "metrics.json").write_text(json.dumps(dict(fingerprint=job["fingerprint"], row=made)))
    return {**head, **made}


def chosen_settings():
    picks = json.loads((OUT.parent / "r1/selection.json").read_text())["families"]
    return {f: picks[f]["global"]["values"] for f in ("webster", "actuated", "max_pressure")}


def daily(seed, moves, model, days):
    """Counted over true flow when the same hour is counted on several days and averaged."""
    shared, own = [], [[] for _ in range(moves)]
    rng = random.Random(f"open-error-{seed}")
    for _ in range(max(DAYS)):
        s = math.exp(rng.gauss(0, model["common_sd"]))
        shared.append(s)
        for x in own:
            x.append(math.exp(rng.gauss(0, model["own_sd"])))
    return ([statistics.fmean(s * x[d] for d, s in enumerate(shared[:days])) for x in own],
            shared[0], [x[0] for x in own])


def flows(flow, factors):
    out = {}
    for (s, a, b, v), k in zip(flow, factors, strict=True):
        out.setdefault(s, {})[a, b] = v * k
    return out


def arms_for(stage, flow, seed, settings, choice):
    """Arm name to its description. ``flow`` holds the true expected movement flows."""
    actuated, pressure, webster = (dict(settings[k]) for k in ("actuated", "max_pressure", "webster"))
    model, n = error_model(), len(flow)
    one, shared, own = daily(seed, n, model, 1)
    planned = dict(saturation_flow=1200.0, max_cycle_s=90)
    if stage == "open_dev":
        arms = {}
        for loss in LOSSES:
            for g, p in ACTUATED_GRID:
                arms[f"actuated_g{g}_p{p}_loss{loss}"] = dict(
                    kind="actuated", values=dict(max_green_s=g, gap_s=p), loss=f"random_{loss}")
            for i in PRESSURE_GRID:
                arms[f"max_pressure_i{i}_loss{loss}"] = dict(
                    kind="max_pressure", values=dict(interval_s=i), loss=f"random_{loss}")
        for f in FACTORS:
            arms[f"forecast_f{f:g}"] = dict(kind="forecast", values=actuated, flow=flows(flow, one),
                                            extra=dict(planned, factor=f))
        return arms
    arms = dict(
        actuated=dict(kind="actuated", values=actuated),
        max_pressure=dict(kind="max_pressure", values=pressure),
        second_pressure=dict(kind="second", values=pressure),
        webster_truth=dict(kind="webster", values=webster, flow=flows(flow, [1] * n)),
        webster_shared=dict(kind="webster", values=webster, flow=flows(flow, [shared] * n)),
        webster_own=dict(kind="webster", values=webster, flow=flows(flow, own)),
        forecast=dict(kind="forecast", values=actuated, flow=flows(flow, one),
                      extra=dict(planned, factor=choice["factor"])),
        forecast_loss20=dict(kind="forecast", values=actuated, flow=flows(flow, one), loss="random_20",
                             extra=dict(planned, factor=choice["factor"])))
    for d in DAYS:
        arms[f"webster_days{d}"] = dict(kind="webster", values=webster,
                                        flow=flows(flow, daily(seed, n, model, d)[0]))
    for loss in LOSSES:
        for f, usual in (("actuated", actuated), ("max_pressure", pressure)):
            arms[f"{f}_loss{loss}"] = dict(kind=f, values=usual, loss=f"random_{loss}")
            arms[f"{f}_retuned{loss}"] = dict(kind=f, values=choice[f"{f}_{loss}"], loss=f"random_{loss}")
            arms[f"{f}_outage{loss}"] = dict(kind=f, values=usual, loss=f"outage_{loss}")
    for f, usual in (("actuated", actuated), ("max_pressure", pressure)):
        arms[f"{f}_bikes20"] = dict(kind=f, values=usual, loss="motorcycle_20")
    return arms


def task(study, shares, code, arm, name, head, route, folder):
    family = {"second": "max_pressure", "forecast": "actuated"}.get(arm["kind"], arm["kind"])
    cell = (head["pattern"], head["level_veh_h"], head["seed"])
    job = batch.make_job(study, st.make(family, arm["values"]), cell,
                         dict(path=route, sha256=head["routes_sha256"]), shares, code[:2])
    if "flow" in arm:
        job["flow"] = arm["flow"]
    plain = {k: v for k, v in arm.items() if k != "flow"}
    key = [job["fingerprint"], code, name, plain,
           sorted([s, *m, v] for s, x in arm["flow"].items() for m, v in x.items()) if "flow" in arm else 0]
    job.update(arm=plain, folder=str(folder / f"{name}_{head['seed']}"),
               fingerprint=hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest())
    return job, dict(head, arm=name)


def code_version():
    here = Path(__file__).parent
    return [batch.harness_sha(), batch.runner_sha(),
            *(batch.sha(here / f) for f in ("run_open.py", "open_controllers.py", "run_margin.py"))]


def drawn_tasks(stage, pool, choice, replicates):
    rm.STAGES.update(STAGES)
    study, made = rm.schedules(stage, pool)
    shares, settings, code = batch.design_shares(study), chosen_settings(), code_version()
    return [task(study, shares, code, arm, name, row, Path(item["folder"]) / f"{row['seed']}.rou.xml",
                 CACHE / stage)
            for item in made for row in item["rows"][:replicates]
            for name, arm in arms_for(stage, item["flow"], item["rows"][0]["seed"], settings, choice).items()]


def mix_schedule(item):
    study, gates, name, level, share, seed = item
    path = CACHE / "mix" / f"{name}_{level}_{round(100 * share)}_{seed}.rou.xml"
    rest = 1 - DEFAULT_MIX["motorcycle"]
    mix = {k: share if k == "motorcycle" else v * (1 - share) / rest for k, v in DEFAULT_MIX.items()}
    if not path.is_file():
        net = batch.network(study.plan.corridor)[0]
        write_routes(NET, generate_demand(net, gates, study.patterns[name], study.plan.gateway_weight, seed=seed,
                                          mix=mix, vehicles_per_hour=level, duration_s=3600), path)
    return dict(pattern=name, level_veh_h=level, share=share, seed=seed, routes_sha256=batch.sha(path)), path


def mix_tasks(pool):
    study = batch.load_study("r1")
    net = batch.network(study.plan.corridor)[0]
    gates = find_gateways(parse_sumo_net(batch.PARENT), net, list(study.plan.gateway_weight))
    items = [(study, gates, p, v, share, 284001 + 16 * (3 * i + j) + r)
             for i, p in enumerate(study.patterns) for j, v in enumerate(rm.LEVELS)
             for share in MIXES for r in range(16)]
    shares, settings, code = batch.design_shares(study), chosen_settings(), code_version()
    return [task(study, shares, code, dict(kind=f, values=settings[f]), f, head, path,
                 CACHE / "mix" / f"{round(100 * head['share'])}_{head['pattern']}_{head['level_veh_h']}")
            for head, path in pool.map(mix_schedule, items) for f in ("actuated", "max_pressure")]


def officer_tasks(pool):
    rm.STAGES.update(STAGES)
    study, made = rm.schedules("open_eval", pool)
    shares, settings, code = batch.design_shares(study), chosen_settings(), code_version()
    return [task(study, shares, code, dict(kind=f, values=settings[f], officer=d), f"{f}_officer{d}", row,
                 Path(item["folder"]) / f"{row['seed']}.rou.xml", CACHE / "officer")
            for item in made for row in item["rows"][:1]
            for f in ("actuated", "max_pressure") for d in (0, *TAKEOVERS)]


def recovery(base, other, end, window=60):
    """Seconds from handback to the first minute whose queue is within 5% or two vehicles of control."""
    a, b = (np.convolve(x[end:], np.ones(window) / window, "valid") for x in (base, other))
    hit = np.flatnonzero(b <= a + np.maximum(0.05 * a, 2))
    return int(hit[0]) if hit.size else ""


def officer_table(rows):
    """Replace the queue series by recovery time and extra queue, against the same run untouched."""
    base = {(r["seed"], r["arm"].rsplit("_", 1)[0]): r for r in rows if r["arm"].endswith("officer0")}
    out = []
    for r in rows:
        control, length = r["arm"].rsplit("_officer", 1)
        a, b = np.array(base[r["seed"], control]["queue"], float), np.array(r["queue"], float)
        end = TAKEOVER_START + int(length)
        if len(a) != 3600 or (a[:TAKEOVER_START] != b[:TAKEOVER_START]).any():
            raise ValueError("the runs differ before the takeover")
        during, after = slice(TAKEOVER_START, end), slice(end, end + 900)
        out.append({**{k: v for k, v in r.items() if k != "queue"}, "takeover_s": int(length), "controller": control,
                    "recovery_s": recovery(a, b, end) if int(length) else 0,
                    "extra_queue_during_veh_h": round(float((b - a)[during].sum()) / 3600, 4),
                    "extra_queue_after_veh_h": round(float((b - a)[after].sum()) / 3600, 4)})
    return out


def choose():
    """Lowest case-balanced mean per loss rate and controller. Ties go to the first listed."""
    cells = defaultdict(list)
    for r in csv.DictReader((OUT / "development.csv").open(encoding="utf8")):
        cells[r["arm"]].append(float(r["mean_delay_s"]))
    if {len(v) for v in cells.values()} != {72}:
        raise ValueError("incomplete development table")
    mean = {a: statistics.fmean(v) for a, v in cells.items()}
    record = {}
    for loss in LOSSES:
        g, p = min(ACTUATED_GRID, key=lambda x: mean[f"actuated_g{x[0]}_p{x[1]}_loss{loss}"])
        record[f"actuated_{loss}"] = dict(max_green_s=g, gap_s=p)
        record[f"max_pressure_{loss}"] = dict(
            interval_s=min(PRESSURE_GRID, key=lambda i: mean[f"max_pressure_i{i}_loss{loss}"]))
    record["factor"] = min(FACTORS, key=lambda f: mean[f"forecast_f{f:g}"])
    record["means_s"] = {a: round(v, 3) for a, v in sorted(mean.items())}
    (OUT / "choice.json").write_text(json.dumps(record, indent=1) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("develop", "choose", "evaluate", "mix", "officer"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, help="run this many evenly spaced jobs and write no table")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.step == "choose":
        print(json.dumps(choose(), indent=1))
        return
    record = json.loads((OUT.parent / "r1/equivalence.json").read_text())
    if record["runner_sha256"] != batch.runner_sha():
        raise ValueError("the runner changed since its equivalence check")
    backend.load_libsumo()
    with ProcessPoolExecutor(args.workers) as pool:
        if args.step == "develop":
            todo = drawn_tasks("open_dev", pool, None, 1)
        elif args.step == "evaluate":
            todo = drawn_tasks("open_eval", pool, json.loads((OUT / "choice.json").read_text()), 2)
        else:
            todo = mix_tasks(pool) if args.step == "mix" else officer_tasks(pool)
        if args.limit:
            todo = todo[:: max(1, len(todo) // args.limit)]
        rows = []
        for row in pool.map(simulate, todo):
            rows.append(row)
            if len(rows) % 50 == 0:
                print(len(rows), "/", len(todo), flush=True)
    if not args.limit:
        if args.step == "officer":
            rows = officer_table(rows)
        name = dict(develop="development", evaluate="evaluation").get(args.step, args.step)
        (OUT / f"{name}.csv").write_text(text(rows), encoding="utf8", newline="\n")
    print("complete", len(rows), flush=True)


if __name__ == "__main__":
    main()
