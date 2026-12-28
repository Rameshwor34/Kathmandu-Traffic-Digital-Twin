"""Single corrective screen for inflow limitation on the 24 existing follow-up routes.

Use the untreated trace at t+300 and the existing controller's weighted queue
as a proxy for potential inflow. No new stage, timing parameter or threshold.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor

import probe_information as p
from analyse_information import read, save


def restrict(weights, queue, blocked, normal):
    loads = [
        sum(weight * queue[move] for move, weight in row.items() if move[1] in blocked)
        for row in weights
    ]
    if loads[normal] == min(loads):
        return normal
    return loads.index(min(loads))


class Throttle(p.Monitor):
    def start(self, conn, signals):
        # Disable the old binary gate. Preserve normal start, storage and step logic.
        gate = self.mode == "gate"
        if gate:
            self.mode = "limited"
        super().start(conn, signals)
        self.warnings = self.switches = self.holds = 0
        if not gate:
            return
        ctrl = self.ctrl
        normal = ctrl.decide

        def decide(conn, driver):
            if (
                driver.signal != p.TARGET
                or self.now > 3300
                or (driver.green_s - ctrl.context.timing.min_green_s) % ctrl.interval
            ):
                return normal(conn, driver)
            blocked = self.oracle[self.now + 299]
            if not blocked:
                return normal(conn, driver)
            self.warnings += 1
            if ctrl._queues is None:
                ctrl._queues = ctrl.queues(conn)
            pressure = ctrl.pressures(p.TARGET, ctrl._queues)
            best = max(pressure)
            default = (
                pressure.index(best) if best > pressure[driver.stage] else driver.stage
            )
            chosen = restrict(
                ctrl.weights[p.TARGET], ctrl._queues[p.TARGET], blocked, default
            )
            if chosen != default:
                self.decisions += 1
                self.switches += int(chosen != driver.stage)
                self.holds += int(chosen == driver.stage)
            if chosen != driver.stage:
                driver.request(chosen)

        ctrl.decide = decide

    def diagnostics(self):
        return {
            "warning_decisions": self.warnings,
            "changed_switches": self.switches,
            "changed_holds": self.holds,
        }


def replay(row):
    base, gate = p.probe(row, Throttle, "limited_gate", gate_only=True)
    if "blocked_seconds" in row and int(base["blocked_seconds"]) != int(
        row["blocked_seconds"]
    ):
        raise ValueError("blockage mismatch")
    if not gate["gate_actions"] and any(
        gate[k] != base[k]
        for k in ("mean_delay_s", "teleports", "target_green_seconds", "unfinished")
    ):
        raise ValueError("unexplained trajectory change")
    return dict(
        pattern=row["pattern"],
        draw=row["draw"],
        seed=row["seed"],
        baseline_s=base["mean_delay_s"],
        saved_s=round(base["mean_delay_s"] - gate["mean_delay_s"], 3),
        baseline_teleports=base["teleports"],
        baseline_unfinished=base["unfinished"],
        **{
            k: v
            for k, v in gate.items()
            if k
            not in (
                "arm",
                "mode",
                "pattern",
                "seed",
                "hidden",
                "hidden_in_cohort",
                "recovery_s",
                "change_s",
            )
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Freeze the rule and use previously unprobed draws 5–31.",
    )
    args = parser.parse_args()
    rows = [
        r
        for r in read(p.OUT / "follow.csv")
        if r["arm"] == "max_pressure" and r["mode"] == "base"
    ]
    if args.confirm:
        rows = [
            r
            for r in read(p.m.R2 / "runs_medium.csv")
            if r["arm"] == "max_pressure"
            and r["level_veh_h"] == "2500"
            and 5 <= int(r["draw"]) <= 31
        ]
    expected = 162 if args.confirm else 24
    if len(rows) != expected or len({r["seed"] for r in rows}) != expected:
        raise ValueError("unexpected design")
    with ProcessPoolExecutor(args.workers) as pool:
        results = []
        for result in pool.map(replay, rows):
            results.append(result)
            if len(results) % 10 == 0:
                print(len(results), "pairs completed", flush=True)
    save(p.OUT / ("gate_confirm.csv" if args.confirm else "limited_gate.csv"), results)
    print(len(results), "pairs")
