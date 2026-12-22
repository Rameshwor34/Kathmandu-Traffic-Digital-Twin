"""Run the two missing arms of the fallback factorial on the replication routes.

The bounded and fallback policies differ in two settings, the switching margin and
the wait that triggers priority. These arms change one setting at a time.
See research/results/movement/diagnosis/README.md.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor

from compare_movement import warnings
from movement_dqn import Movement
from movement_runs import SWEEP, WORK, inputs, run, sha
from replicate_fallback import CASES, PINS
from report_recovery import NEW_ARMS, read, validate_new

PREFIX = "recovery_"


def make_arm(ctx, arm):
    """bounded150 keeps the learned margin. deadline fixes it at 10 with the 60 s limit."""
    if arm == "bounded150":
        controller = Movement(ctx, 14, "bounded", 0, 3000)
        controller.priority_limit = 150
        return controller
    if arm == "deadline":
        return Movement(ctx, 14, "deadline", 0, 3000)
    raise ValueError(f"unknown arm {arm!r}")


def episode(job):
    arm, case, prefix = job
    controller = make_arm(inputs(SWEEP)[-1], arm)
    row = run(case, prefix + arm, controller)
    return dict(policy=arm, **row, priority=controller.counts["priority"],
                votes_changed=controller.counts["different"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--replay", action="store_true",
                        help="run again in separate folders and compare with the published tables")
    args = parser.parse_args()
    for path, expected in PINS.items():
        # The parent network only matters when routes are generated. They are reused here.
        if path.name != "valley_v2.net.xml" and sha(path) != expected:
            raise ValueError(f"frozen input mismatch: {path.name}")
    prefix = PREFIX + "replay_" if args.replay else PREFIX
    jobs = [(arm, case, prefix) for case in CASES for arm in NEW_ARMS]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(episode, jobs))
    events = []
    for arm in NEW_ARMS:
        subset = [r for r in runs if r["policy"] == arm]
        events.extend(dict(policy=arm, **e) for e in warnings(subset, prefix + arm))
    validate_new(runs, events)
    if args.replay:
        for name, rows in (("runs.csv", runs), ("events.csv", events)):
            if [{k: str(v) for k, v in r.items()} for r in rows] != read(name):
                raise ValueError(f"replay differs from {name}")
        print("all replay metrics and warning records matched")
    else:
        (WORK / "recovery.json").write_text(
            json.dumps(dict(runs=runs, events=events), indent=2), encoding="utf-8")
    print(f"reconciled {len(runs)} episodes and {len(events)} starts")


if __name__ == "__main__":
    main()
