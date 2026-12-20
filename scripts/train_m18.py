"""Simulation-only graph forecasting and shared DQN training on the four S8 signals."""
import json
import sys
from collections import deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traffic_twin.experiments.controllers import ControllerContext, _StageController, controlled_links
from traffic_twin.experiments.plan import load_plan
from traffic_twin.experiments.runner import approach_edges, run_once
from traffic_twin.study import TUNING, SWEEP, results, sha
from traffic_twin.sumo.corridor import load_corridor, verify_corridor
from traffic_twin.sumo.net_audit import parse_sumo_net
from traffic_twin.sumo.traci_runner import load_traci

OUT = ROOT/"data/models/m18"


class Network:
    """Two-layer ReLU network with a linear readout and clipped squared-error gradients."""
    def __init__(self, inputs, outputs, rng):
        self.w = rng.normal(0, np.sqrt(2/inputs), (inputs, 32))
        self.b = np.zeros(32)
        self.v = rng.normal(0, .1, (32, outputs))
        self.c = np.zeros(outputs)

    def predict(self, x):
        return np.maximum(x @ self.w + self.b, 0) @ self.v + self.c

    def train(self, x, target, rate):
        h = np.maximum(x @ self.w + self.b, 0)
        error = np.clip(h @ self.v + self.c - target, -1, 1)/len(x)
        hidden = (error @ self.v.T)*(h > 0)
        self.w -= rate*x.T @ hidden
        self.b -= rate*hidden.sum(axis=0)
        self.v -= rate*h.T @ error
        self.c -= rate*error.sum(axis=0)


class Agent:
    def __init__(self, rng):
        self.rng = rng
        self.online = Network(10, 2, rng)
        self.memory = deque(maxlen=4096)
        self.steps = 0
        self.sync()

    def sync(self):
        from copy import deepcopy
        self.target = deepcopy(self.online)

    def learn(self, previous, action, reward, state, discount):
        self.memory.append((previous,action,reward,state,discount))
        if len(self.memory)<128:
            return
        sample = [self.memory[i] for i in self.rng.integers(len(self.memory),size=32)]
        x, a, r, after, gamma = map(np.asarray,zip(*sample))
        values = self.online.predict(x)
        future = self.target.predict(after)
        future[after[:,-1]>=1,0] = -np.inf
        values[np.arange(len(a)),a] = r+gamma*future.max(axis=1)
        self.online.train(x, values, .004)
        self.steps += 1
        if self.steps%200 == 0:
            self.sync()


class Adaptive(_StageController):
    def __init__(self, context, agent, epsilon):
        super().__init__({},context)
        self.agent, self.epsilon = agent, epsilon
        self.last, self.edges, self.trace = {}, {}, []
        self.halting = load_traci().constants.LAST_STEP_VEHICLE_HALTING_NUMBER

    def prepare(self, conn):
        for s,d in self.drivers.items():
            links = controlled_links(conn,s)
            self.edges[s] = [{l.from_edge for l,ch in zip(links,state) if ch in 'Gg'}
                             for state in d.stages]

    def step(self, conn, time_s):
        self.counts = {e:v[self.halting] for e,v in conn.edge.getAllSubscriptionResults().items()}
        self.trace.append([sum(self.counts[e] for e in self.context.approaches[s]) for s in self.drivers])
        super().step(conn,time_s)

    def decide(self, conn, driver):
        if driver.green_s % 6:
            return
        s = driver.signal
        i = list(self.drivers).index(s)
        state = np.zeros(10)
        for k,edges in enumerate(self.edges[s]):
            state[k] = sum(self.counts.get(e,0) for e in edges)/30
        state[4+driver.stage] = 1
        state[8] = self.trace[-1][i]/50
        state[9] = driver.green_s/self.context.timing.max_green_s
        if s in self.last and self.epsilon:
            prev, action, start = self.last[s]
            waits = np.asarray(self.trace[start:])[:,i]
            self.agent.learn(prev,action,-waits.sum()/300,state,.95**(len(waits)/6))
        if state[9]>=1:
            action = 1
        elif self.epsilon and self.agent.rng.random()<self.epsilon:
            action = int(self.agent.rng.integers(2))
        else:
            action = int(self.agent.online.predict(state).argmax())
        self.last[s] = (state,action,len(self.trace))
        if action:
            driver.request((driver.stage+1)%len(driver.stages))


def samples(traces, adjacency):
    # Shared graph convolution: local lag features plus normalized neighbour messages.
    xs, ys = [], []
    for trace in traces:
        q = np.asarray(trace,dtype=float)[600:2400]/50
        local = np.stack([q[60:-30],q[30:-60],q[:-90]],axis=-1)
        xs.append(np.concatenate([local,adjacency @ local],axis=-1).reshape(-1,6))
        ys.append(q[90:].reshape(-1,1))
    return np.concatenate(xs), np.concatenate(ys)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    rng = np.random.default_rng(1801)
    agent = Agent(rng)
    path = ROOT/"data/derived/s6_subnet/corridor.net.xml"
    net = parse_sumo_net(path)
    plan = load_plan(SWEEP)
    corridor = load_corridor(ROOT/plan.corridor)
    ids = [j["id"] for j in corridor["junctions"]]
    checked = verify_corridor(net,corridor)
    if checked["problems"]:
        raise ValueError(checked["problems"])
    adj = np.zeros((4,4))
    for link in checked["links"]:
        adj[ids.index(link["to"]),ids.index(link["from"])] = 1
    adj /= adj.sum(axis=1,keepdims=True)
    context = ControllerContext(plan.signal_timing,{s:net.tl_logics[s]["phases"] for s in ids},
                                approach_edges(net,ids,plan.queue_reach_m))
    report = dict(label="Synthetic SUMO learning experiment", seed=1801, network=sha(path), episodes=[])
    traces = [[],[]]
    for test,config in enumerate((TUNING,SWEEP)):
        batch = load_plan(config)
        rows, manifest = results(config)
        if sha(path)!=manifest["subnet_sha256"]:
            raise ValueError("wrong net")
        for run in batch.runs:
            if run.controller.name!=("actuated" if test else "gap_3") or run.level not in (1500,2500):
                continue
            if test and run.seed not in (201,202):
                continue
            row = next(r for r in rows if r["controller"]==run.controller.name and
                       r["pattern"]==run.pattern.name and int(r["seed"])==run.seed and
                       int(r["level_veh_h"])==run.level)
            routes = ROOT/".ktdt_cache/experiments"/batch.id/"demand"/run.demand_id/"routes.rou.xml"
            if sha(routes)!=row["routes_sha256"]:
                raise ValueError("wrong demand")
            policy = Adaptive(context,agent,0 if test else max(.05,.5-.04*len(traces[0])))
            metrics = run_once(net_path=path, net=net, routes_path=routes, controller=policy,
                signals=ids,timeline=batch.timeline,seed=run.seed,timing=batch.signal_timing,
                workdir=ROOT/".ktdt_cache/m18"/run.demand_id,queue_reach_m=batch.queue_reach_m,
                time_to_teleport_s=batch.time_to_teleport_s)
            if metrics["signal_violations"] or metrics["short_all_red"]:
                raise ValueError("signal monitor failed")
            traces[test].append(policy.trace)
            report["episodes"].append(dict(split="test" if test else "train", demand=run.demand_id,
                route_sha256=row["routes_sha256"], delay=metrics["mean_delay_s"],
                actuated_delay=float(row["mean_delay_s"]),teleports=metrics["teleports"],
                collisions=metrics["collisions"],queue=metrics["mean_queue_veh"]))
            print(len(report["episodes"]),run.demand_id,metrics["mean_delay_s"],flush=True)
    if list(map(len,traces)) != [12,12]:
        raise ValueError("incomplete splits")
    train, y = samples(traces[0],adj)
    test, target = samples(traces[1],adj)
    graph = Network(6,1,rng)
    for _ in range(5000):
        i = rng.integers(len(y),size=128)
        graph.train(train[i],y[i],.008)
    report.update(updates=agent.steps, horizon_s=30,
        graph_mae=float(np.mean(abs(graph.predict(test)-target))*50),
        persistence_mae=float(np.mean(abs(test[:,:1]-target))*50))
    for name,model in [("graph",graph),("dqn",agent.online)]:
        np.savez(OUT/(name+".npz"), adjacency=adj, **vars(model))
    np.savez_compressed(OUT/"queues.npz", train=traces[0], test=traces[1])
    (OUT/"results.json").write_text(json.dumps(report,indent=2)+"\n",newline="\n")
    print(report["graph_mae"], report["persistence_mae"])


if __name__ == "__main__":
    main()
