"""Replay the max-pressure follow-up with unmasked stopped-on-red observations."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

import probe_information as p
from analyse_information import read, save


def topology(signal, stages, links, exits):
    if not exits or not set(exits) <= {link.to_edge for link in links}:
        raise ValueError("unmapped corridor exit")
    for size in range(1, len(exits) + 1):
        for blocked in combinations(sorted(exits), size):
            options = p.gate_options(stages, links, blocked)
            yield {
                "signal": signal,
                "blocked": "|".join(blocked),
                "stages": "|".join(stages),
                "available": "|".join(map(str, options)),
                "n_available": len(options),
                "switch_possible": int(0 < len(options) < len(stages)),
            }


def group(index):
    a, b = (state[index] in "gG" for state in p.MAIN_STATES)
    if not (a or b):
        raise ValueError("unserved link")
    return "shared" if a and b else "a" if a else "b"


class Spells:
    def __init__(self):
        self.prev = {}
        self.stats = Counter()
        for g in ("a", "b", "shared"):
            for name in (
                "stopped_veh_s",
                "red_veh_s",
                "longest_red_s",
                "red_spells",
                "reach60",
                "reach120",
            ):
                self.stats[g + "_" + name] = 0

    def observe(self, stopped):
        current = {}
        for v, index, colour in stopped:
            tag = group(index) + "_"
            self.stats[tag + "stopped_veh_s"] += 1
            if colour not in "rR":
                continue
            key = v, index
            n = current[key] = self.prev.get(key, 0) + 1
            self.stats[tag + "red_veh_s"] += 1
            self.stats[tag + "longest_red_s"] = max(
                n, self.stats[tag + "longest_red_s"]
            )
            if n in (1, 60, 120):
                self.stats[tag + ("red_spells" if n == 1 else f"reach{n}")] += 1
        self.prev = current


class Detail(p.Monitor):
    def start(self, conn, signals):
        super().start(conn, signals)
        self.spells = Spells()
        self.incoming = sorted({link.from_edge for link in self.links})
        self.design = []
        if set(self.ctrl.drivers[p.TARGET].stages) != set(p.MAIN_STATES):
            raise ValueError("unexpected target stages")
        for signal, driver in sorted(self.ctrl.drivers.items()):
            exits = {e for s, e in self.ctrl.context.downstream if s == signal}
            self.design.extend(
                topology(signal, driver.stages, self.ctrl.links[signal], exits)
            )

    def step(self, conn, time_s):
        if 600 < time_s <= 2400:
            state = conn.trafficlight.getRedYellowGreenState(p.TARGET)
            stopped = []
            for edge in self.incoming:
                for v in conn.edge.getLastStepVehicleIDs(edge):
                    if conn.vehicle.getSpeed(v) >= 0.1:
                        continue
                    tls = conn.vehicle.getNextTLS(v)
                    if (
                        tls
                        and tls[0][0] == p.TARGET
                        and 0 <= tls[0][2] <= self.ctrl.reach
                    ):
                        idx = tls[0][1]
                        if not 0 <= idx < len(state):
                            raise ValueError("invalid link")
                        stopped.append((v, idx, state[idx]))
            self.spells.observe(stopped)
        super().step(conn, time_s)

    def diagnostics(self):
        return dict(design=self.design, reach_m=self.ctrl.reach, **self.spells.stats)


def replay(row):
    return p.probe(dict(row, follow=True), Detail, "service_audit")


def validate(results, reference):
    refs = {(r["seed"], r["mode"]): r for r in reference if r["arm"] == "max_pressure"}
    if len(refs) != 120 or len(results) != 120:
        raise ValueError("incomplete replay")
    for r in results:
        ref = refs.pop((str(r["seed"]), r["mode"]))
        for k, v in ref.items():
            if str(r[k]) != v:
                raise ValueError(
                    f"replay diverged {r['seed']} {r['mode']} {k} {r[k]} != {v}"
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    rows = [
        r
        for r in read(p.m.R2 / "runs_medium.csv")
        if r["arm"] == "max_pressure"
        and int(r["draw"]) in range(1, 5)
        and r["level_veh_h"] == "2500"
    ]
    results = []
    design = None
    with ProcessPoolExecutor(args.workers) as pool:
        for block in pool.map(replay, rows):
            for r in block:
                check = r.pop("design")
                if design is None:
                    design = check
                if design != check:
                    raise ValueError("signal plan changed")
                results.append(r)
            print(len(results), "replays", flush=True)
    validate(results, read(p.OUT / "follow.csv"))
    save(p.OUT / "service.csv", results)
    save(p.OUT / "gate_options.csv", design)
