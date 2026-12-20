"""Double DQN selects a service floor on major stages of SUMO gap actuation."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import replace
from functools import partial
import json

import numpy as np

from dqn_study import CACHE, ROOT, SWEEP, TUNING, batch, cases, simulate
from train_m18 import Network, load_traci
from traffic_twin.experiments.controllers import ActuatedController, controlled_links, stages_from_program

FLOORS = (6, 12, 18)
GAMMA = .98  # per second
MODEL = ROOT / "research/results/dqn/weights.json"


def select_action(values, served, total):
    """Reserve heavily queued stages for gap actuation."""
    if served > 2 or total > 20:
        return 0
    return int(np.argmax(values))


class Green(ActuatedController):
    def __init__(self, ctx, mode, seed):
        super().__init__({"max_gap_s": 3, "detector_gap_s": 2}, ctx)
        self.mode = mode
        self.rng = np.random.default_rng(seed)
        self.q = Network(10, 3, self.rng)
        if mode in ("learned", "wide"):
            weights = json.loads(MODEL.read_text())
            for key in vars(self.q):
                setattr(self.q, key, np.asarray(weights[key]))
        self.transitions = []
        self.choices = Counter()
        self.durations = {}
        self.active = {}
        self.previous = {}
        self.cost = Counter()
        self.constants = load_traci().constants

    def start(self, conn, signals):
        # Leave headroom for SUMO's duration override within the 60 s envelope.
        original = self.context
        self.context = replace(original, timing=replace(original.timing, max_green_s=42))
        super().start(conn, signals)
        self.context = original
        self.signals = list(signals)
        self.served = {}
        self.main = {}
        for s in signals:
            self.durations[s] = Counter()
            stages = stages_from_program(self.context.programs[s])
            links = controlled_links(conn, s)
            self.main[s] = {state for state, duration in stages if duration > 6}
            self.served[s] = {state: {link.from_edge for link, c in zip(links, state) if c == "G"}
                              for state, _ in stages}

    def step(self, conn, time_s):
        values = conn.edge.getAllSubscriptionResults()
        halted = {k: v[self.constants.LAST_STEP_VEHICLE_HALTING_NUMBER] for k, v in values.items()}
        queues = [sum(halted[e] for e in self.context.approaches[s]) for s in self.signals]
        for i, s in enumerate(self.signals):
            v = conn.trafficlight.getSubscriptionResults(s)
            state = v[self.constants.TL_RED_YELLOW_GREEN_STATE]
            if s in self.previous:
                start = self.previous[s][0]
                self.cost[s] += GAMMA**(time_s-start-1) * (queues[i]+.1*sum(queues))/500
            if s in self.active:
                old, start, floor = self.active[s]
                if state == old:
                    continue
                duration = int(time_s-start)
                if not floor <= duration <= self.context.timing.max_green_s:
                    raise ValueError((s, floor, duration))
                self.durations[s][duration] += 1
                del self.active[s]
            if state not in self.served[s]:
                continue
            self.active[s] = state, time_s, 6
            if state not in self.main[s]:
                continue
            served = sum(halted.get(e, 0) for e in self.served[s][state])
            other = max(0, queues[i]-served)
            x = np.array([served/15, other/30, queues[i]/40, sum(queues)/100,
                          float(served > 0), float(served >= 5), *np.eye(4)[i]])
            if s in self.previous:
                start, obs, action = self.previous[s]
                self.transitions.append((obs, action, -self.cost[s], x, GAMMA**(time_s-start)))
            if self.mode == "explore":
                action = int(self.rng.integers(3))
            elif self.mode == "wide":
                action = int(self.q.predict(x).argmax())
            elif self.mode == "learned":
                action = select_action(self.q.predict(x), served, sum(queues))
            else:
                action = FLOORS.index(int(self.mode))
            self.previous[s] = time_s, x, action
            self.cost[s] = 0
            floor = FLOORS[action]
            self.active[s] = state, time_s, floor
            self.choices[floor] += 1
            if floor > 6:
                conn.trafficlight.setPhaseDuration(s, floor-1)


def episode(demand, config, mode):
    seed = 0
    if mode == "explore":
        seed = 10100 + cases(TUNING, [101, 102], [1500, 2500]).index(demand)

    def factory(ctx):
        nonlocal policy
        policy = Green(ctx, mode, seed)
        return policy

    policy = None
    row = simulate(config, demand, mode, factory)
    if mode == "explore":
        return policy.transitions
    return row


def fit(transitions):
    x, a, r, after, discount = map(np.asarray, zip(*transitions))
    rng = np.random.default_rng(1820)
    q = Network(10, 3, rng)
    target = deepcopy(q)
    for step in range(6000):
        idx = rng.integers(len(a), size=128)
        values = q.predict(x[idx])
        best = q.predict(after[idx]).argmax(axis=1)
        bootstrap = target.predict(after[idx])[np.arange(len(idx)), best]
        values[np.arange(len(idx)), a[idx]] = r[idx] + discount[idx]*bootstrap
        q.train(x[idx], values, .025)
        if (step+1) % 300 == 0:
            target = deepcopy(q)
    if not np.all(np.isfinite(q.predict(x))):
        raise ValueError("nonfinite Q values")
    trained = {k: v.tolist() for k, v in vars(q).items()}
    (CACHE / "weights.json").write_text(json.dumps(trained, indent=2) + "\n", newline="\n")
    if trained != json.loads(MODEL.read_text()):
        raise ValueError("Retrained weights differ from the frozen model")
    print("training transitions", len(a), "greedy choices", Counter(q.predict(x).argmax(axis=1)))


def train():
    with ProcessPoolExecutor(max_workers=6) as pool:
        rollouts = pool.map(partial(episode, config=TUNING, mode="explore"),
                            cases(TUNING, [101], [1500, 2500]))
        fit([t for rollout in rollouts for t in rollout])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["train", "validate", "test", "stress", "ablate", "additional"])
    stage = parser.parse_args().stage
    if stage == "train":
        train()
    elif stage == "validate":
        for mode in ("learned", "6", "wide", "12", "18"):
            batch(partial(episode, config=TUNING, mode=mode),
                  cases(TUNING, [102], [1500, 2500]), "validation_" + mode)
    elif stage == "ablate":
        batch(partial(episode, config=SWEEP, mode="6"),
              cases(SWEEP, [201, 202], [1500, 2500]), stage)
    else:
        levels = {"test": [1500, 2500], "additional": [1000, 2000], "stress": [3000]}[stage]
        batch(partial(episode, config=SWEEP, mode="learned"),
              cases(SWEEP, range(201, 213), levels), stage)
