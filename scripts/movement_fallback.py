"""Evaluate overload policies with the original 300-second teleport threshold."""
import argparse

from movement_dqn import Movement, evaluate, demands, cases, SWEEP


def mode_for_level(level):
    """Select once from the scheduled S8 volume, before observing any outcomes."""
    if level not in (1000, 1500, 2000, 2500, 3000):
        raise ValueError("outside the evaluated S8 levels")
    return "fallback" if level == 3000 else "bounded"


def make_controller(context, level):
    return Movement(context, 14, mode_for_level(level), 0, level)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", nargs="?", default="fallback",
                        choices=("fallback", "relief", "longer", "reserve", "late", "split"))
    name = parser.parse_args().policy
    jobs = cases(SWEEP, range(201, 213), [3000])
    jobs += [d for seed in range(301, 305) for d in demands(seed)[-3:]]
    if name == "longer":
        evaluate(jobs, "bounded", 18, name)
    else:
        evaluate(jobs, name, 12 if name == "split" else 14, name)
