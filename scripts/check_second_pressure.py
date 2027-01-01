"""Why do the two max-pressure versions differ? One run, both asked about the same traffic.

The first version drives the signals. Every second that any signal may decide, the second version
counts the same vehicles and names its stage. Added after the evaluation, so it explains the
equivalence test of open/plan.md (question M) and does not replace it.
"""
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

import run_open as ro
from open_controllers import SecondPressure
from traffic_twin.experiments.controllers import MaxPressureController


class Both(MaxPressureController):
    def start(self, conn, signals):
        super().start(conn, signals)
        self.other = SecondPressure({**self.parameters, "lengths": ro.lengths()}, self.context)
        self.other.start(SimpleNamespace(trafficlight=Silent(conn.trafficlight)), signals)
        self.tally = Counter()

    def decide(self, conn, driver):
        if not (driver.green_s - self.context.timing.min_green_s) % self.interval:
            if self._queues is None:
                self._queues = self.queues(conn)
                self.again = self.other.waiting(conn)
            first = self.pressures(driver.signal, self._queues)
            second = self.other.worth(driver.signal, self.again)
            mine = {m: n for q in self._queues.values() for m, n in q.items() if n}
            t = self.tally
            t["decisions"] += 1
            t["same_stage"] += first.index(max(first)) == second.index(max(second))
            t["same_pressure"] += all(abs(a - b) < 1e-9 for a, b in zip(first, second))
            t["vehicles_first"] += sum(mine.values())
            t["vehicles_second"] += sum(self.again.values())
            # Ask the second calculation about the first count: this isolates the formula.
            t["same_formula"] += all(abs(a - b) < 1e-9 for a, b in zip(first, self.other.worth(driver.signal, mine)))
        super().decide(conn, driver)


class Silent:
    def __init__(self, light):
        self.light = light

    def setRedYellowGreenState(self, *_):  # noqa: N802
        return None

    def __getattr__(self, name):
        return getattr(self.light, name)


def one(item):
    job, head = item
    made = []

    def make(kind, parameters, context):
        made.append(Both(parameters, context))
        return made[0]
    original, ro.batch.make_controller = ro.batch.make_controller, make
    try:
        row = ro.batch.execute(dict(job, folder=job["folder"] + "_both"))
    finally:
        ro.batch.make_controller = original
    return row["mean_delay_s"], dict(made[0].tally)


def main():
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 2) as pool:
        choice = json.loads((ro.OUT / "choice.json").read_text())
        todo = [x for x in ro.drawn_tasks("open_eval", pool, choice, 1) if x[1]["arm"] == "max_pressure" and x[1]["draw"] == 0]
        rows = list(pool.map(one, todo))
    table = {(r["pattern"], r["level_veh_h"], r["seed"]): r for r in ro.csv.DictReader((ro.OUT / "evaluation.csv").open())
             if r["arm"] == "max_pressure"}
    total = Counter()
    for (delay, tally), (_, head) in zip(rows, todo):
        if abs(delay - float(table[head["pattern"], str(head["level_veh_h"]), str(head["seed"])]["mean_delay_s"])) > 1e-3:
            raise ValueError("watching changed the run")
        total.update(tally)
    out = dict(runs=len(rows), **total)
    (ro.OUT / "second_pressure_check.json").write_text(json.dumps(out, indent=1) + "\n")
    print(out)


if __name__ == "__main__":
    main()
