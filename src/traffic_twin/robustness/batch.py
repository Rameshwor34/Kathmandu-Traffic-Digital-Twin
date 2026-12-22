"""Demand preparation and resumable batches for the robustness studies."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import yaml

from traffic_twin.experiments.controllers import ControllerContext, make_controller
from traffic_twin.experiments.demand import expected_movement_flow, generate_demand, write_routes
from traffic_twin.experiments.plan import load_plan
from traffic_twin.experiments.runner import ExperimentError, approach_edges
from traffic_twin.experiments.subnet import find_gateways
from traffic_twin.robustness.backend import SUMO_VERSION, run_inprocess
from traffic_twin.robustness.settings import Setting
from traffic_twin.sumo.corridor import load_corridor, verify_corridor
from traffic_twin.sumo.net_audit import parse_sumo_net

ROOT = Path(__file__).resolve().parents[3]
NET = ROOT / "data/derived/s6_subnet/corridor.net.xml"
PARENT = ROOT / "data/derived/valley_sumonet_v2/valley_v2.net.xml"
CACHE = ROOT / ".ktdt_cache/robustness"
MIN_FREE_BYTES = 2 * 1024**3


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _code(folder: str, names: Iterable[str] | None = None) -> str:
    """Same construction as scripts/run_experiments.py::code_sha256."""
    digest = hashlib.sha256(f"Eclipse SUMO sumo {SUMO_VERSION.split()[1]}".encode())
    paths = sorted((ROOT / "src/traffic_twin" / folder).glob("*.py"))
    for path in paths:
        if names is None or path.name in names:
            digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def harness_sha() -> str:
    return _code("experiments")


def runner_sha() -> str:
    """Code in this package that can change a run. Analysis code is left out."""
    return _code("robustness", {"backend.py", "batch.py", "settings.py"})


@dataclass(frozen=True)
class Study:
    config: Mapping[str, Any]
    plan: Any
    frozen: Mapping[str, Mapping[str, Any]]
    patterns: Mapping[str, Any]


def load_study(name: str) -> Study:
    config = yaml.safe_load((ROOT / f"configs/robustness/{name}.yaml").read_text(encoding="utf-8"))
    if sha(NET) != config["subnet_sha256"]:
        raise ValueError("the corridor subnetwork differs from the pinned one")
    if harness_sha() != config["harness_sha256"]:
        raise ValueError("traffic_twin.experiments differs from the pinned harness")
    plan = load_plan(ROOT / config["base"])
    frozen = {r.controller.kind: dict(r.controller.parameters) for r in plan.runs}
    return Study(config, plan, frozen, {r.pattern.name: r.pattern for r in plan.runs})


@lru_cache(maxsize=1)
def network(corridor: str) -> tuple[Any, list[str], dict]:
    net = parse_sumo_net(NET)
    checked = verify_corridor(net, load_corridor(ROOT / corridor))
    if checked["problems"]:
        raise ValueError(f"corridor rejected: {checked['problems']}")
    signals = [j["id"] for j in load_corridor(ROOT / corridor)["junctions"]]
    downstream = {(k["from"], k["edges"][0]): (k["to"], k["edges"][-1]) for k in checked["links"]}
    return net, signals, downstream


def demand_id(pattern: str, level: int, seed: int) -> str:
    return f"{pattern}_{level:05d}/seed_{seed:04d}"


def _write_demand(job: tuple) -> None:
    study, pattern, level, seed, gateways, target = job
    net = network(study.plan.corridor)[0]
    trips = generate_demand(net, gateways, study.patterns[pattern], study.plan.gateway_weight,
                            vehicles_per_hour=level, duration_s=study.plan.timeline.end, seed=seed)
    partial = target.parent / "partial" / "routes.rou.xml"
    write_routes(NET, trips, partial)
    os.replace(partial, target)
    shutil.rmtree(partial.parent)


def prepare(study: Study, cells: Sequence[tuple[str, int, int]], workers: int) -> dict[str, dict]:
    """Write missing route files and Webster's design flows. Existing files are reused."""
    folder = CACHE / study.config["id"]
    paths = {demand_id(*c): folder / "demand" / demand_id(*c) / "routes.rou.xml" for c in cells}
    missing = [c for c in cells if not paths[demand_id(*c)].is_file()]
    shares_path = folder / "design_shares.json"
    if missing or not shares_path.is_file():
        net, signals, _ = network(study.plan.corridor)
        gateways = find_gateways(parse_sumo_net(PARENT), net, list(study.plan.gateway_weight))
        jobs = [(study, *c, gateways, paths[demand_id(*c)]) for c in missing]
        with ProcessPoolExecutor(workers) as pool:
            list(pool.map(_write_demand, jobs))
        if not shares_path.is_file():
            shares = {}
            for name, pattern in study.patterns.items():
                flows = expected_movement_flow(NET, net, gateways, pattern, study.plan.gateway_weight,
                                               signals, folder / "design" / f"{name}.rou.xml")
                shares[name] = {s: [[a, b, v] for (a, b), v in m.items()] for s, m in flows.items()}
            shares_path.write_text(json.dumps(shares, indent=1), encoding="utf-8")
    return {k: {"path": p, "sha256": sha(p)} for k, p in paths.items()}


def design_shares(study: Study) -> dict[str, dict]:
    raw = json.loads((CACHE / study.config["id"] / "design_shares.json").read_text(encoding="utf-8"))
    return {p: {s: {(a, b): v for a, b, v in m} for s, m in x.items()} for p, x in raw.items()}


def make_job(study: Study, setting: Setting, cell: tuple[str, int, int], route: Mapping[str, Any],
             shares: Mapping[str, Any], code: tuple[str, str]) -> dict[str, Any]:
    pattern, level, seed = cell
    plan = study.plan
    parameters, max_green = setting.controller(
        study.frozen[setting.family], plan.signal_timing.min_green_s, plan.signal_timing.max_green_s)
    timing = replace(plan.signal_timing, max_green_s=max_green)
    flow = {s: {m: v * level for m, v in moves.items()} for s, moves in shares[pattern].items()}
    inputs = {
        "net": study.config["subnet_sha256"], "code": code, "sumo": SUMO_VERSION,
        "routes": route["sha256"], "kind": setting.family, "parameters": parameters,
        "timing": vars(timing), "timeline": vars(plan.timeline), "seed": seed,
        "reach": plan.queue_reach_m, "teleport": plan.time_to_teleport_s,
        # Only Webster reads the expected flows.
        "flow": [[s, *m, v] for s, x in flow.items() for m, v in x.items()]
        if setting.family == "webster" else None,
    }
    key = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    demand = demand_id(*cell)
    return {
        "setting": setting.id, "family": setting.family, "demand": demand, "pattern": pattern,
        "level_veh_h": level, "seed": seed, "routes": str(route["path"]),
        "routes_sha256": route["sha256"], "parameters": parameters, "timing": timing, "flow": flow,
        "timeline": plan.timeline, "corridor": plan.corridor, "reach": plan.queue_reach_m,
        "teleport": plan.time_to_teleport_s, "fingerprint": key,
        "folder": str(CACHE / study.config["id"] / "runs" / setting.id / demand),
    }


KEYS = ("setting", "family", "demand", "pattern", "level_veh_h", "seed", "routes_sha256")


def stored(job: Mapping[str, Any]) -> dict[str, Any] | None:
    path = Path(job["folder"]) / "metrics.json"
    if path.is_file():
        result = json.loads(path.read_text(encoding="utf-8"))
        if result["fingerprint"] == job["fingerprint"]:
            return result["row"]
    return None


def execute(job: dict[str, Any]) -> dict[str, Any]:
    net, signals, downstream = network(job["corridor"])
    reach = float(job["parameters"].get("reach_m", job["reach"]))
    context = ControllerContext(
        timing=job["timing"], programs={s: net.tl_logics[s]["phases"] for s in signals},
        approaches=approach_edges(net, signals, reach), downstream=downstream,
        expected_flow=job["flow"])
    metrics = run_inprocess(
        net_path=NET, routes_path=job["routes"], timing=job["timing"], signals=signals,
        controller=make_controller(job["family"], job["parameters"], context),
        approaches=approach_edges(net, signals, job["reach"]), timeline=job["timeline"],
        seed=job["seed"], workdir=job["folder"], time_to_teleport_s=job["teleport"])
    row = {**{k: job[k] for k in KEYS}, **metrics}
    path = Path(job["folder"]) / "metrics.json"
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps({"fingerprint": job["fingerprint"], "row": row}, indent=1),
                       encoding="utf-8")
    os.replace(partial, path)
    return row


def run_batch(jobs: Sequence[dict[str, Any]], workers: int, budget_s: float | None = None,
              ) -> tuple[list[dict[str, Any] | None], list[str]]:
    """Rows in job order, ``None`` where still missing, plus the errors.

    Finished runs are reused. With ``budget_s`` no new run starts after that time, so a
    batch can be continued by calling it again.
    """
    rows = [stored(j) for j in jobs]
    todo = [i for i, r in enumerate(rows) if r is None]
    errors: list[str] = []
    started = time.monotonic()
    if not todo:
        return rows, errors
    if shutil.disk_usage(CACHE).free < MIN_FREE_BYTES:
        raise RuntimeError("less than 2 GiB free, batch not started")
    with ProcessPoolExecutor(workers) as pool:
        queue, running = iter(todo), {}

        def submit() -> None:
            if budget_s is not None and time.monotonic() - started > budget_s:
                return
            i = next(queue, None)
            if i is not None:
                running[pool.submit(execute, jobs[i])] = i

        for _ in range(workers):
            submit()
        while running:
            future = next(as_completed(running))
            i = running.pop(future)
            try:
                rows[i] = future.result()
            except (ExperimentError, ValueError) as exc:
                errors.append(f"{jobs[i]['setting']} {jobs[i]['demand']}: {exc}")
            submit()
    return rows, errors


def check_pairing(rows: Sequence[Mapping[str, Any]]) -> None:
    """Every setting saw the same bytes, and no run broke a signal rule."""
    routes: dict[str, str] = {}
    for row in rows:
        if routes.setdefault(row["demand"], row["routes_sha256"]) != row["routes_sha256"]:
            raise ValueError(f"unpaired routes for {row['demand']}")
        if int(row["signal_violations"]) or int(row["short_all_red"]):
            raise ValueError(f"unsafe run {row['setting']} {row['demand']}")
        if sum(int(row[k]) for k in ("finished", "unfinished", "never_inserted")) != int(row["cohort"]):
            raise ValueError(f"lost trips in {row['setting']} {row['demand']}")
    if len(set(routes.values())) != len(routes):
        raise ValueError("two demands share one route file")


__all__ = ["CACHE", "NET", "ROOT", "Study", "check_pairing", "demand_id", "design_shares",
           "harness_sha", "load_study", "make_job", "prepare", "run_batch", "runner_sha", "sha"]
