"""Select a compatible green using live turn demand and a learned hold decision."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from copy import deepcopy
from functools import partial
import argparse
import json

import numpy as np

from movement_runs import WORK, ROOT, run, inputs, SWEEP, actuate
from dqn_study import cases
from train_m18 import Network, _StageController

REPORT = ROOT / "research/results/movement"
GAMMA = .975
PRIORITY_LIMITS = {
    "bounded": 60, "deadline": 60,
    "fallback": 150, "relief": 150, "reserve": 150, "late": 150, "split": 150,
}


def action_mask(state):
    # No demand to serve, a gap in the current stream or a binding service limit.
    if state[7] >= 1 or state[5] >= 1:
        return 1
    if state[1] == 0:
        return 0
    if state[2] == 0 and state[1] > state[0]:
        return 1
    return -1


class Movement(_StageController):
    def __init__(self, ctx, bias, mode, seed, level):
        super().__init__({}, ctx)
        self.bias, self.mode, self.level = bias, mode, level
        self.priority_limit = PRIORITY_LIMITS.get(mode)
        self.rng = np.random.default_rng(seed)
        self.memory = []
        self.last = {}
        self.loss = Counter()
        self.counts = Counter()
        if mode in ("learned", "unguarded", "bounded"):
            self.net = Network(12, 2, self.rng)
            for k, v in json.loads((REPORT / "weights.json").read_text()).items():
                setattr(self.net, k, np.array(v))

    def start(self, conn, signals):
        self.ids = list(signals)
        if self.level >= 2500:
            # Use gap detectors at the two closely spaced western intersections.
            lower = self.bias if self.level == 3000 else 6
            first_turn = 8 if self.mode == "split" else 6
            actuate(conn, signals[:2], self.context, profile=iter([
                [(6, 60)]*3, [(6, 20), (first_turn, 10), (6, 60), (lower, 35)]]))
            signals = signals[2:]
        super().start(conn, signals)

    def prepare(self, conn):
        self.served_phase = None
        if self.mode in ("reserve", "late"):
            self.previous = {}
            self.counts["extensions"] = 0
        if self.mode == "relief":
            self.counts["extensions"] = 0

    def step(self, conn, time_s):
        self.now = time_s
        if self.mode in ("reserve", "late"):
            threshold = 180 if self.mode == "late" else 90
            for signal, target, lanes, duration in (
                ("durbar_marg", 3, ("169442477_2",), 10),
                ("313286659", 0, ("171215516#0_1", "171215516#1_1", "172138201#0_1"), 30),
            ):
                phase = conn.trafficlight.getPhase(signal)
                if phase == target and self.previous.get(signal) != phase:
                    if any(conn.vehicle.getWaitingTime(v) >= threshold for lane in lanes
                           for v in conn.lane.getLastStepVehicleIDs(lane)):
                        conn.trafficlight.setPhaseDuration(signal, duration - 1)
                        self.counts["extensions"] += 1
                self.previous[signal] = phase
        if self.mode == "relief":
            s = "durbar_marg"
            phase = conn.trafficlight.getPhase(s)
            if phase != self.served_phase:
                self.served_phase = phase
                self.since = time_s
                # Recheck at entry to either short protected-turn phase.
                if phase in (3, 9):
                    state = conn.trafficlight.getRedYellowGreenState(s)
                    blocked = (v for e in self.context.approaches[s]
                               for v in conn.edge.getLastStepVehicleIDs(e)
                               if conn.vehicle.getWaitingTime(v) >= 150)
                    for v in blocked:
                        tls = conn.vehicle.getNextTLS(v)
                        if (tls and tls[0][0] == s and 0 <= tls[0][2] <= 30
                                and tls[0][1] >= 0 and state[tls[0][1]] == "G"):
                            conn.trafficlight.setPhaseDuration(s, 19)
                            self.counts["extensions"] += 1
                            break
            if time_s-self.since >= 60:
                raise ValueError("maximum green exceeded")
        if self.mode == "train":
            for s, (start, _, _) in self.last.items():
                queue = sum(conn.edge.getLastStepHaltingNumber(e) for e in self.context.approaches[s])
                self.loss[s] += GAMMA**(time_s-start-1)*queue/150
        super().step(conn, time_s)

    def decide(self, conn, driver):
        if driver.green_s % 3:
            return
        s, current = driver.signal, driver.stage
        stages = driver.stages
        score = [0.] * len(stages)
        near = [0.] * len(stages)
        oldest = [0.] * len(stages)
        for edge in self.context.approaches[s]:
            for vehicle in conn.edge.getLastStepVehicleIDs(edge):
                tls = conn.vehicle.getNextTLS(vehicle)
                if not tls or tls[0][0] != s:
                    continue
                _, link, dist, _ = tls[0]
                if not 0 <= dist < 150 or link < 0:
                    continue
                wait = conn.vehicle.getWaitingTime(vehicle)
                speed = conn.vehicle.getSpeed(vehicle)
                weight = max(.05, 1-dist/110) + min(.7, wait/100)
                for j, stage in enumerate(stages):
                    color = stage[link]
                    if color not in "Gg":
                        continue
                    factor = 1 if color == "G" or all(p[link] != "G" for p in stages) else .05
                    score[j] += factor * weight
                    if dist < max(15, speed*3):
                        near[j] += factor
                    oldest[j] = max(oldest[j], wait*factor)
        other = max((j for j in range(len(stages)) if j != current), key=score.__getitem__)
        x = np.array([score[current]/10, score[other]/10, near[current]/4, near[other]/4,
                      oldest[current]/75, oldest[other]/75, sum(score)/30, driver.green_s/60,
                      *np.eye(4)[self.ids.index(s)]])
        fixed = action_mask(x)
        prior = int(score[other] > score[current] + 10*min(1, near[current]) + .1)
        if self.priority_limit is not None:
            # A busy through stage must not repeatedly outrank an old protected turn.
            urgent = max(range(len(stages)), key=oldest.__getitem__)
            limit = self.priority_limit
            if oldest[urgent] >= limit and urgent != current and oldest[urgent] > oldest[current]:
                other, fixed = urgent, 1
                self.counts["priority"] += 1
        if fixed >= 0:
            action = fixed
        elif self.mode == "train":
            action = int(self.rng.integers(2)) if self.rng.random() < .25 else prior
        elif self.mode == "bounded":
            # A Q vote can move the switching margin by two vehicle equivalents.
            vote = int(self.net.predict(x).argmax())
            margin = 8 if vote else 12
            action = int(score[other] > score[current] + margin*min(1, near[current]) + .1)
        elif self.mode in ("learned", "unguarded"):
            action = int(self.net.predict(x).argmax())
            if (self.mode == "learned" and self.level >= 2500 and near[current]
                    and (driver.green_s < 18 or score[current] >= score[other])):
                action = 0
        else:
            action = prior
        if fixed < 0:
            self.counts["free"] += 1
            self.counts["different"] += int(action != prior)
            self.counts["switch"] += action
        if self.mode == "train":
            if s in self.last:
                start, before, choice = self.last[s]
                self.memory.append((before, choice, -self.loss[s], x, GAMMA**(self.now-start), fixed))
            self.loss[s] = 0
            self.last[s] = self.now, x, action
        if action:
            driver.request(other)


def demands(seed):
    return [f"{p}_{level:05}/seed_{seed:04}" for level in (1500, 2500, 3000)
            for p in ("balanced", "north_south", "to_centre")]


def episode(demand, mode, bias):
    level = int(demand.split("/")[0].rsplit("_", 1)[1])
    seed = 0
    if mode == "train":
        seed = int(demand[-4:])*100 + demands(int(demand[-4:])).index(demand)
    policy = Movement(inputs(SWEEP)[-1], bias, mode, seed, level)
    row = run(demand, mode+str(bias), policy)
    if mode in PRIORITY_LIMITS:
        row["priority"] = policy.counts["priority"]
    row.update(policy.counts)
    return (row, policy.memory)


def train(transitions):
    x, actions, rewards, after, discount, fixed = map(np.asarray, zip(*transitions))
    rng = np.random.default_rng(1903)
    online = Network(12, 2, rng)
    target = deepcopy(online)
    for step in range(12000):
        idx = rng.integers(len(x), size=128)
        best = online.predict(after[idx]).argmax(axis=1)
        best = np.where(fixed[idx] < 0, best, fixed[idx])
        boot = target.predict(after[idx])[np.arange(len(idx)), best]
        values = online.predict(x[idx])
        values[np.arange(len(idx)), actions[idx]] = rewards[idx] + discount[idx]*boot
        online.train(x[idx], values, .025)
        if (step+1)%400 == 0:
            target = deepcopy(online)
    weights = {k: v.tolist() for k,v in vars(online).items()}
    (WORK/"weights.json").write_text(json.dumps(weights, indent=2, allow_nan=False)+"\n", newline="\n")
    print("Fitted", len(actions), "transitions")


def evaluate(jobs, mode, bias, name):
    with ProcessPoolExecutor(max_workers=8) as pool:
        runs = list(pool.map(partial(episode, mode=mode, bias=bias), jobs))
    (WORK / (name+".json")).write_text(json.dumps([r for r,_ in runs], indent=2))
    if mode == "train":
        train([t for _, data in runs for t in data])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["train", "prior", "learned", "unguarded", "stress", "test", "ablate",
                                         "bounded", "deadline"])
    args = parser.parse_args()
    if args.mode in ("bounded", "deadline"):
        evaluate(cases(SWEEP, range(201, 213), [3000, 2500, 2000, 1500, 1000]),
                 args.mode, 14, args.mode)
    elif args.mode == "stress":
        evaluate(cases(SWEEP, range(201, 213), [3000]), "learned", 14, "stress")
    elif args.mode == "test":
        evaluate(cases(SWEEP, range(201, 213), [1000, 1500, 2000, 2500]), "learned", 14, "test")
    elif args.mode == "ablate":
        evaluate(cases(SWEEP, range(201, 213), [1000, 1500, 2000, 2500, 3000]), "prior", 14, "ablate")
    else:
        jobs = demands(103)+demands(104) if args.mode == "train" else demands(105)
        evaluate(jobs, args.mode, 14 if args.mode == "learned" else 18, args.mode)
