"""Run the prospective fallback comparison defined in research/methodology/fallback_replication.md."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor

from compare_movement import warnings
from movement_dqn import Movement, REPORT
from movement_fallback import make_controller
from movement_runs import NET, REPLICATION_SEEDS, ROOT, SWEEP, WORK, inputs, prepare, run, sha
from report_replication import PATTERNS, POLICIES, SEEDS, demand, read, validate

CASES = tuple(demand(s, p) for s in SEEDS for p in PATTERNS)
PARENT = ROOT / "data/derived/valley_sumonet_v2/valley_v2.net.xml"
PINS = {
    PARENT: "053f1dd9a41e7e39dcc6026274ef0f31956e4e26d79e54c445522764215fa914",
    NET: "4a08722f950a2f71a0f6aedc3f8de4260957cc717b03e6acf0607917973176bd",
    REPORT / "weights.json": "a95a0ae44f679507b86ecfd551768019d4e8c0670c029e2226b0b61b70df5dab",
}


def episode(job):
    policy, case, prefix = job
    ctx = inputs(SWEEP)[-1]
    controller = (make_controller(ctx, 3000) if policy == "fallback"
                  else Movement(ctx, 14, "bounded", 0, 3000))
    row = run(case, prefix + policy, controller)
    return dict(policy=policy, **row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--replay", action="store_true",
                        help="reuse cached routes and compare all runs against the published tables")
    args = parser.parse_args()
    for path, expected in PINS.items():
        if sha(path) != expected:
            raise ValueError(f"frozen input mismatch: {path.name}")
    plan = inputs(SWEEP)[0]
    if tuple(plan.timeline.window) != (600, 2400) or plan.timeline.end != 3600:
        raise ValueError("unexpected timeline")
    if SEEDS != REPLICATION_SEEDS:
        raise ValueError("unexpected replication seeds")
    prefix = "replication_replay_" if args.replay else "replication_"
    if not args.replay:
        prepare(SEEDS, [3000])
    jobs = [(policy, case, prefix) for case in CASES for policy in POLICIES]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = list(pool.map(episode, jobs))
    events = []
    for policy in POLICIES:
        subset = [r for r in runs if r["policy"] == policy]
        events.extend(dict(policy=policy, **e) for e in warnings(subset, prefix + policy))
    validate(runs, events)
    if args.replay:
        for name, rows in (("runs.csv", runs), ("events.csv", events)):
            if [{k: str(v) for k, v in r.items()} for r in rows] != read(name):
                raise ValueError(f"replay differs from {name}")
        print("all replay metrics and warning records matched")
    else:
        (WORK / "replication.json").write_text(json.dumps(dict(runs=runs, events=events), indent=2))
    print(f"reconciled {len(runs)} episodes and {len(events)} starts")


if __name__ == "__main__":
    main()
