"""Audit the M18 pilot and run paired SUMO comparisons on S8 inputs."""
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np

from train_m18 import (Adaptive, Agent, ControllerContext, OUT, ROOT, SWEEP, TUNING,
                       approach_edges, load_corridor, load_plan, parse_sumo_net,
                       results, run_once, sha)

CACHE = ROOT / ".ktdt_cache/dqn"
NET = ROOT / "data/derived/s6_subnet/corridor.net.xml"


class Audit(Adaptive):
    def prepare(self, conn):
        super().prepare(conn)
        self.durations = {s: Counter() for s in self.drivers}
        self.choices = Counter()

    def decide(self, conn, driver):
        if driver.green_s % 6:
            return
        super().decide(conn, driver)
        action = self.last[driver.signal][1]
        self.choices["forced" if driver.green_s == 60 else ("advance" if action else "hold")] += 1
        if action:
            self.durations[driver.signal][driver.green_s] += 1


@lru_cache
def inputs(config):
    plan = load_plan(config)
    rows, manifest = results(config)
    if sha(NET) != manifest["subnet_sha256"]:
        raise ValueError("subnet mismatch")
    net = parse_sumo_net(NET)
    ids = [j["id"] for j in load_corridor(ROOT / plan.corridor)["junctions"]]
    ctx = ControllerContext(plan.signal_timing, {s: net.tl_logics[s]["phases"] for s in ids},
                            approach_edges(net, ids, plan.queue_reach_m))
    return plan, rows, net, ids, ctx


def cases(config, seeds, levels):
    return [r.demand_id for r in inputs(config)[0].runs if r.controller.name ==
            ("actuated" if config == SWEEP else "gap_3") and r.seed in seeds and r.level in levels]


def simulate(config, demand, name, factory, *, teleport_s=300):
    plan, rows, net, ids, ctx = inputs(config)
    run = next(r for r in plan.runs if r.demand_id == demand)
    routes = ROOT / ".ktdt_cache/experiments" / plan.id / "demand" / demand / "routes.rou.xml"
    digest = sha(routes)
    matches = [r for r in rows if (r["pattern"], int(r["level_veh_h"]), int(r["seed"])) ==
               (run.pattern.name, run.level, run.seed)]
    if not matches or any(r["routes_sha256"] != digest for r in matches):
        raise ValueError("unmatched routes")
    folder = CACHE / name / demand
    policy = factory(ctx)
    m = run_once(net_path=NET, net=net, routes_path=routes, controller=policy,
                 signals=ids, timeline=plan.timeline, seed=run.seed, timing=plan.signal_timing,
                 workdir=folder, queue_reach_m=plan.queue_reach_m, time_to_teleport_s=teleport_s)
    if m["signal_violations"] or m["short_all_red"]:
        raise ValueError("signal monitor failed")
    reasons, lanes = Counter(), Counter()
    warnings = [line for line in (folder / "sumo.log").read_text().splitlines()
                if "Teleporting vehicle" in line]
    begin, end = plan.timeline.window
    for line in warnings:
        reason, lane, time = re.search(r"waited too long \((.*?)\), lane='(.*?)', time=([\d.]+)\.$", line).groups()
        if begin <= float(time) < end:
            reasons[reason] += 1
            lanes[lane] += 1
    if sum(reasons.values()) != m["teleports"]:
        raise ValueError("unreconciled teleport warnings")
    row = {k: m[k] for k in ("mean_delay_s", "p95_delay_s", "mean_queue_veh", "throughput_veh_h",
                              "teleports", "collisions", "unfinished", "never_inserted", "load_growth")}
    row.update(demand=demand, routes_sha256=digest, reasons=reasons, lanes=lanes,
               full_teleports=len(warnings), choices=policy.choices, greens=policy.durations)
    print(name, demand, row["mean_delay_s"], row["teleports"], len(warnings), flush=True)
    return row


def pilot(demand):
    agent = Agent(np.random.default_rng(1801))
    with np.load(OUT / "dqn.npz") as weights:
        for key in vars(agent.online):
            setattr(agent.online, key, weights[key])
    row = simulate(SWEEP, demand, "pilot", lambda ctx: Audit(ctx, agent, 0))
    original = json.loads((ROOT / "research/results/m18/results.json").read_text())
    ref = next(r for r in original["episodes"] if r["demand"] == demand)
    for a, b in (("mean_delay_s", "delay"), ("teleports", "teleports"),
                 ("routes_sha256", "route_sha256"), ("mean_queue_veh", "queue")):
        if row[a] != ref[b]:
            raise ValueError((a, row[a], ref[b]))
    return row


def batch(worker, demands, name):
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(worker, demands))
    (CACHE / (name + ".json")).write_text(json.dumps(rows, indent=2) + "\n", newline="\n")


if __name__ == "__main__":
    batch(pilot, cases(SWEEP, [201, 202], [1500, 2500]), "pilot")
