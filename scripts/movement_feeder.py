"""Test longer minimum greens for the western feeder and protected right turn."""
from concurrent.futures import ProcessPoolExecutor
import json

from movement_dqn import Movement, _StageController, actuate, cases, demands
from movement_runs import SWEEP, WORK, inputs, run


class Feeder(Movement):
    def start(self, conn, signals):
        self.ids = list(signals)
        actuate(conn, signals[:2], self.context, profile=iter([
            [(12, 60), (6, 60), (6, 60)],
            [(6, 20), (10, 20), (6, 60), (14, 35)],
        ]))
        _StageController.start(self, conn, signals[2:])


def simulate(demand):
    policy = Feeder(inputs(SWEEP)[-1], 14, "bounded", 0, 3000)
    row = run(demand, "feeder", policy)
    row["priority"] = policy.counts["priority"]
    row.update(policy.counts)
    return row


if __name__ == "__main__":
    jobs = cases(SWEEP, range(201, 213), [3000])
    jobs += [d for seed in range(301, 305) for d in demands(seed)[-3:]]
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(simulate, jobs))
    (WORK / "feeder.json").write_text(json.dumps(rows, indent=2))
