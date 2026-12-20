"""Check whether removing waiting-time teleportation changes the high-load result."""
from dqn_green import Green
from dqn_study import CACHE, SWEEP, batch, cases, simulate
import json


def disabled(demand):
    return simulate(SWEEP, demand, "off", lambda ctx: Green(ctx, "learned", 0), teleport_s=-1)


if __name__ == "__main__":
    affected = [r["demand"] for r in json.loads((CACHE / "test.json").read_text())
                if r["full_teleports"]]
    batch(disabled, affected + cases(SWEEP, range(201, 213), [3000]), "sensitivity")
