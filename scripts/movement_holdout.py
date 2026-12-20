"""Post-development high-load confirmation on four unused route and simulator seeds."""
from concurrent.futures import ProcessPoolExecutor
import json

from movement_merge import make_policy
from movement_dqn import demands
from movement_runs import prepare, WORK, run


def episode(job):
    name, d = job
    policy = make_policy(name)
    row = run(d, "fresh_"+name, policy)
    row["policy"] = name
    return row


if __name__ == "__main__":
    seeds = range(301, 305)
    prepare(seeds, [3000])
    jobs = [(name, d) for seed in seeds for d in demands(seed)[-3:]
            for name in ("bounded", "deadline", "actuated", "max_pressure")]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(episode, jobs))
    (WORK/"fresh.json").write_text(json.dumps(rows, indent=2))
