"""Synthetic alternate screens A/B/C. One R2 medium draw, paired seeds at 2,500 veh/h."""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_r2_missed as m

from traffic_twin.experiments.controllers import controlled_links
from traffic_twin.robustness import batch, settings

TARGET = "31151322"
START, END = 900, 1500
MAIN_STATES = ("GGgGrrrrrr", "rrrGGgGGgg")
OUT = m.R2.parent / "information"


def schedule(seed):
    """Shared across policies. Leave at least ten minutes to observe recovery."""
    rng = random.Random(8319000 + seed)
    start = rng.randint(720, 1080)
    return start, start + rng.randint(300, 720)


def recovery_after(a, b, end, window):
    """Index zero is second 1. Compare the first window after handback at end."""
    if len(a) != len(b) or len(a) < 2400 or not (0 < window <= 2400 - end):
        raise ValueError("incomplete follow-up")

    def means(x):
        acc = np.cumsum([0, *x[end:2400]])
        return (acc[window:] - acc[:-window]) / window

    ref = means(a)
    hits = np.flatnonzero(means(b) <= ref + np.maximum(0.05 * ref, 2))
    return int(hits[0]) if hits.size else "censored"


def service(states):
    """Longest observed absence of each full green, including clipped ends."""
    if len(states) != 1800 or not set(MAIN_STATES).intersection(states):
        raise ValueError("unexpected phase trace")
    result = {}
    for label, green in zip(("a", "b"), MAIN_STATES):
        times = [i for i, state in enumerate(states) if state == green]
        result[label + "_green_s"] = len(times)
        result[label + "_gap_s"] = int(np.diff([-1, *times, len(states)]).max() - 1)
    return result


def select_hidden(vehicles, seed, mode, count=None):
    """Same rounded number in both conditions, without replacement."""
    eligible = [v for v in vehicles if mode == "random" or vehicles[v] == "motorcycle"]
    if count is None:
        count = round(len(vehicles) * 0.10)
    if count > len(eligible):
        raise ValueError("not enough motorcycles")
    return set(
        sorted(eligible, key=lambda v: hashlib.sha256(f"{seed}|{v}".encode()).digest())[
            :count
        ]
    )


def recovery(base, intervention):
    """First full minute within 5% of the control queue, allowing two vehicles of slack."""
    a, b = np.asarray(base), np.asarray(intervention)
    if len(a) != len(b):
        raise ValueError("different horizons")
    for t in range(END, 2400 - 59):
        v = a[t : t + 60].mean()
        if b[t : t + 60].mean() <= v + max(0.05 * v, 2):
            return t - END
    return "censored"


def gate_options(stages, links, blocked):
    """Full stages with no protected or permissive movement into blocked exits."""
    if any(len(s) != len(links) for s in stages):
        raise ValueError("unmatched stage and movement counts")
    return [
        i
        for i, state in enumerate(stages)
        if not any(
            c in "gG" and link.to_edge in blocked for c, link in zip(state, links)
        )
    ]


class Monitor:
    def __init__(self, control, mode, hidden, vehicle_classes, oracle, strata):
        self.ctrl, self.mode, self.hidden = control, mode, hidden
        self.classes, self.oracle = vehicle_classes, oracle
        self.q, self.stage_counts, self.storage = [], Counter(), []
        self.decisions = 0
        self.begin, self.end = START, END
        self.states = []
        self.weights = {}
        if mode == "corrected":
            for group in strata:
                bikes = {v for v in group if vehicle_classes[v] == "motorcycle"}
                weight = len(bikes) / len(bikes - hidden)
                self.weights.update(dict.fromkeys(bikes, weight))

    def start(self, conn, signals):
        self.ctrl.start(conn, signals)
        context = self.ctrl.context
        self.edges = sorted({e for edges in context.approaches.values() for e in edges})
        self.exits = sorted(e for s, e in context.downstream if s == TARGET)
        self.links = controlled_links(conn, TARGET)
        self.native = not hasattr(self.ctrl, "drivers")
        if self.mode in ("random", "motorcycle", "corrected"):
            base = self.ctrl.queues

            def filtered(conn):
                from types import SimpleNamespace

                edge = SimpleNamespace(
                    getLastStepVehicleIDs=lambda e: [
                        v
                        for v in conn.edge.getLastStepVehicleIDs(e)
                        if v not in self.hidden
                    ]
                )
                if self.mode != "corrected":
                    return base(SimpleNamespace(edge=edge, vehicle=conn.vehicle))
                # Inverse inclusion probability, known by construction for this diagnostic.
                queues = {s: Counter() for s in signals}
                for s in signals:
                    for e in context.approaches[s]:
                        for v in edge.getLastStepVehicleIDs(e):
                            tls = conn.vehicle.getNextTLS(v)
                            if tls and tls[0][0] == s and tls[0][2] <= self.ctrl.reach:
                                link = self.ctrl.links[s][tls[0][1]]
                                queues[s][link.from_edge, link.to_edge] += (
                                    self.weights.get(v, 1)
                                )
                return queues

            self.ctrl.queues = filtered
        if not self.native:
            decide = self.ctrl.decide

            def choose(conn, driver):
                if driver.signal == TARGET:
                    if self.mode == "override" and self.begin <= self.now < self.end:
                        if driver.green_s >= 25:
                            driver.request((driver.stage + 1) % len(driver.stages))
                        return
                    if self.mode == "gate" and self.now <= 3300:
                        # Oracle observes entry-blocking queues in the untreated replay only.
                        blocked = self.oracle[self.now + 299]

                        options = gate_options(driver.stages, self.links, blocked)
                        if blocked and options and driver.stage not in options:
                            driver.request(options[0])
                            self.decisions += 1
                            return
                decide(conn, driver)

            self.ctrl.decide = choose

    def step(self, conn, time_s):
        self.now = int(time_s)
        if time_s != len(self.q) + 1:
            raise ValueError("expected one-second steps from second 1")
        light = conn.trafficlight
        state = light.getRedYellowGreenState(TARGET)
        self.q.append(sum(conn.edge.getLastStepHaltingNumber(e) for e in self.edges))
        if 600 < self.now <= 2400:
            self.states.append(state)
        if 600 < self.now <= 2400 and "y" not in state and "G" in state:
            self.stage_counts[state] += 1
        if self.mode == "base" and not self.native and hasattr(self.ctrl, "pressures"):
            # A stopped vehicle within 7.5 m of the upstream end of the outgoing link.
            self.storage.append(
                {
                    e
                    for e in self.exits
                    if any(
                        conn.vehicle.getLanePosition(v) <= 7.5
                        and conn.vehicle.getSpeed(v) < 0.1
                        for v in conn.edge.getLastStepVehicleIDs(e)
                    )
                }
            )
        if (
            self.mode == "override"
            and self.native
            and self.now in (self.begin, self.end)
        ):
            # Preserve phase and time to next change at both hand-offs.
            phase = light.getPhase(TARGET)
            left = max(1, light.getNextSwitch(TARGET) - time_s)
            if self.now == self.begin:
                old = next(
                    x
                    for x in light.getAllProgramLogics(TARGET)
                    if x.programID == "ktdt_actuated"
                )
                phases = [
                    light.Phase(25 if i % 3 == 0 else p.duration, p.state)
                    for i, p in enumerate(old.phases)
                ]
                light.setProgramLogic(
                    TARGET, light.Logic("officer", 0, phase, phases, {})
                )
                light.setProgram(TARGET, "officer")
            else:
                light.setProgram(TARGET, "ktdt_actuated")
            light.setPhase(TARGET, phase)
            light.setPhaseDuration(TARGET, left)
        self.ctrl.step(conn, time_s)


def probe(row, monitor_class=Monitor, cache_name=None, gate_only=False):
    study = batch.load_study("r1")
    chosen = json.loads((m.R2.parent / "r1/selection.json").read_text())["families"]
    family = row["arm"].removesuffix("_nominal")
    seed = int(row["seed"])
    key = row["pattern"], 2500, seed
    draw = int(row["draw"])
    path = batch.CACHE / "r2/medium" / f"{key[0]}_02500/d{draw:02d}/seed_{seed}.rou.xml"
    if batch.sha(path) != row["routes_sha256"]:
        raise ValueError("different demand")
    base = batch.make_job(
        study,
        settings.make(family, chosen[family]["global"]["values"]),
        key,
        {"path": path, "sha256": row["routes_sha256"]},
        batch.design_shares(study),
        (batch.harness_sha(), batch.runner_sha()),
    )
    vehicles = ET.parse(path).findall("vehicle")
    classes = {v.get("id"): v.get("type") for v in vehicles}
    scored = {v.get("id") for v in vehicles if 600 <= float(v.get("depart")) < 2400}
    if len(scored) != int(row["cohort"]):
        raise ValueError("unexpected scoring window")
    output = []
    reference = None
    modes = ["base", "override"]
    if family == "max_pressure":
        modes += ["random", "motorcycle", "corrected", "gate"]
    follow = row.get("follow", False)
    matched = row.get("matched", False) or follow
    strata = [scored, classes.keys() - scored] if matched else [set(classes)]
    if gate_only:
        if family != "max_pressure" or follow or matched:
            raise ValueError("expected a dedicated pressure-gate replay")
        modes = ["base", "gate"]
    elif follow:
        modes = [mode for mode in modes if mode != "gate"]
    elif matched:
        modes = ["base", "random", "motorcycle", "corrected"]
    for mode in modes:
        hidden = set()
        if mode in ("random", "motorcycle", "corrected"):
            for group in strata:
                count = (
                    round(0.1 * len(group))
                    if group == scored
                    else round(0.1 * len(classes)) - len(hidden)
                )
                hidden.update(
                    select_hidden({v: classes[v] for v in group}, seed, mode, count)
                )
        original = batch.make_controller

        def make(
            *args, original=original, mode=mode, hidden=hidden, reference=reference
        ):
            nonlocal monitor
            monitor = monitor_class(
                original(*args),
                mode,
                hidden,
                classes,
                reference.storage if reference else [],
                strata,
            )
            if follow:
                monitor.begin, monitor.end = schedule(seed)
            return monitor

        monitor = None
        batch.make_controller = make
        try:
            result = batch.execute(
                dict(
                    base,
                    folder=str(
                        batch.CACHE
                        / (
                            cache_name
                            or (
                                "follow"
                                if follow
                                else "matched"
                                if matched
                                else "probe"
                            )
                        )
                        / str(seed)
                        / family
                        / mode
                    ),
                )
            )
        finally:
            batch.make_controller = original
        if mode == "base":
            if abs(result["mean_delay_s"] - float(row["mean_delay_s"])) > 0.001:
                raise ValueError(f"baseline mismatch {key} {family}")
            reference = monitor
        output.append(
            dict(
                pattern=key[0],
                seed=seed,
                arm=family,
                mode=mode,
                hidden=len(hidden),
                scheduled=len(classes),
                hidden_in_cohort=len(scored & hidden),
                mean_delay_s=result["mean_delay_s"],
                change_s=round(result["mean_delay_s"] - float(row["mean_delay_s"]), 3),
                recovery_s=recovery(reference.q, monitor.q)
                if mode == "override"
                else "",
                gate_actions=monitor.decisions,
                blocked_seconds=sum(map(bool, reference.storage)),
                target_green_seconds=json.dumps(monitor.stage_counts, sort_keys=True),
                **{
                    k: result[k]
                    for k in (
                        "cohort",
                        "unfinished",
                        "never_inserted",
                        "teleports",
                        "collisions",
                        "short_all_red",
                        "signal_violations",
                        "routes_sha256",
                    )
                },
            )
        )
        if follow:
            extra = dict(
                draw=draw,
                **service(monitor.states),
                begin_s="",
                end_s="",
                recovery_180_s="",
                excess_600_veh_s="",
                p95_delay_s=result["p95_delay_s"],
            )
            if mode == "override":
                begin, end = monitor.begin, monitor.end
                if (
                    reference.q[:begin] != monitor.q[:begin]
                    or reference.states[: begin - 600] != monitor.states[: begin - 600]
                ):
                    raise ValueError("trajectories diverged before takeover")
                extra.update(
                    begin_s=begin,
                    end_s=end,
                    recovery_s=recovery_after(reference.q, monitor.q, end, 60),
                    recovery_180_s=recovery_after(reference.q, monitor.q, end, 180),
                    excess_600_veh_s=sum(monitor.q[end : end + 600])
                    - sum(reference.q[end : end + 600]),
                )
            output[-1].update(extra)
        if hasattr(monitor, "diagnostics"):
            output[-1].update(monitor.diagnostics())
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers", type=int, default=3)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--matched", action="store_true")
    group.add_argument("--follow", action="store_true")
    args = p.parse_args()
    rows = [
        r
        for r in m.read(m.R2 / "runs_medium.csv")
        if r["arm"] in m.ARMS
        and int(r["draw"]) in (range(1, 5) if args.follow else (0,))
        and int(r["level_veh_h"]) == 2500
    ]
    if args.follow:
        if len(rows) != 120:
            raise ValueError("incomplete design")
        rows = [dict(r, follow=True) for r in rows]
    if args.matched:
        rows = [dict(r, matched=True) for r in rows if r["arm"] == "max_pressure"]
    with ProcessPoolExecutor(args.workers) as pool:
        runs = [r for group in pool.map(probe, rows) for r in group]
    (
        OUT
        / (
            "follow.csv"
            if args.follow
            else "matched.csv"
            if args.matched
            else "probes.csv"
        )
    ).write_text(m.text(runs), encoding="utf8", newline="\n")
    print(len(runs), "finished")
