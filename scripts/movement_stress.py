"""Secondary capacity experiment. Preserve actuation on the heavy through link."""
from concurrent.futures import ProcessPoolExecutor
import json
import argparse

from movement_dqn import Movement, demands, cases, actuate, inputs, SWEEP, WORK, run, _StageController


class Arterial(Movement):
    def start(self, conn, signals):
        self.ids = list(signals)
        actuate(conn, signals[:3], self.context, profile=iter([
            [(6, 60)]*3, [(6, 20), (6, 10), (6, 60), (self.bias, 35)], [(6, 60)]*2]))
        _StageController.start(self, conn, signals[3:])


def episode(job):
    demand, floor, mode = job
    policy = Arterial(inputs(SWEEP)[-1], floor, mode, 0, 3000)
    label = "arterial" if mode == "learned" else "no_network"
    row = run(demand, label+str(floor), policy)
    row.update(policy.counts)
    row["floor"] = floor
    return row


def choose(rows):
    def rank(floor):
        group = [r for r in rows if r["floor"] == floor]
        if len(group) != 9 or len({r["demand"] for r in group}) != 9:
            raise ValueError("missing development cases")
        return (sum(r["teleports"] for r in group),
                sum(r["unfinished"] + r["never_inserted"] for r in group),
                sum(r["mean_delay_s"] for r in group))
    return min((6, 14, 22), key=rank)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--ablate", action="store_true")
    args = parser.parse_args()
    development = WORK / "arterial_dev.json"
    if args.evaluate or args.ablate:
        floor = choose(json.loads(development.read_text()))
        jobs = [(d, floor, "prior" if args.ablate else "learned")
                for d in cases(SWEEP, range(201, 213), [3000])]
        destination = WORK / ("arterial_rule.json" if args.ablate else "arterial.json")
    else:
        jobs = [(d, f, "learned") for f in (6, 14, 22) for seed in (103, 104, 105) for d in demands(seed)[-3:]]
        destination = development
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(episode, jobs))
    destination.write_text(json.dumps(rows, indent=2))
