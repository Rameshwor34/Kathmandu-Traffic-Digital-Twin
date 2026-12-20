"""Evaluate overload policies with the original 300-second teleport threshold."""
import argparse

from movement_dqn import evaluate, demands, cases, SWEEP


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", nargs="?", default="fallback",
                        choices=("fallback", "relief", "longer", "reserve"))
    name = parser.parse_args().policy
    jobs = cases(SWEEP, range(201, 213), [3000])
    jobs += [d for seed in range(301, 305) for d in demands(seed)[-3:]]
    if name == "longer":
        evaluate(jobs, "bounded", 18, name)
    else:
        evaluate(jobs, name, 14, name)
