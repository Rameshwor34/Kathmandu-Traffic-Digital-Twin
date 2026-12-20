"""Check libsumo equivalence to archived TraCI before the movement study."""
from concurrent.futures import ProcessPoolExecutor

from movement_runs import inputs, SWEEP, actuate, run
from traffic_twin.experiments.controllers import FixedTimeController


def check(case):
    name, demand = case
    _, rows, _, _, ctx = inputs(SWEEP)

    class Native:
        def start(self, conn, signals):
            actuate(conn, signals, ctx)

        def step(self, conn, now):
            pass

    policy = Native() if name == "actuated" else FixedTimeController({"default_cycle_s": 70}, ctx)
    row = run(demand, "verify_" + name, policy)
    ref = next(r for r in rows if r["controller"] == name and r["routes_sha256"] == row["routes_sha256"])
    different = [k for k in row.keys() & ref.keys() if str(row[k]) != ref[k]]
    if different:
        raise ValueError((name, demand, different))
    return demand


if __name__ == "__main__":
    jobs = [(r.controller.name, r.demand_id) for r in inputs(SWEEP)[0].runs
            if r.controller.name in ("actuated", "fixed_time") and r.seed == 201
            and r.level in (1500, 2500, 3000)]
    with ProcessPoolExecutor(max_workers=8) as pool:
        print("Matched", len(list(pool.map(check, jobs))), "archived runs")
