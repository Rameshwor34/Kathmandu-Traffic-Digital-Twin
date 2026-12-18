"""Expand an experiment config into runs with deterministic identities (S6)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import yaml

from traffic_twin.experiments.controllers import CONTROLLERS
from traffic_twin.experiments.demand import OdPattern
from traffic_twin.experiments.runner import Timeline
from traffic_twin.experiments.signals import SignalError, SignalTiming

_NAME = re.compile(r"^[a-z0-9_]+$")


class PlanError(ValueError):
    """Raised when an experiment config is incomplete or inconsistent."""


@dataclass(frozen=True)
class ControllerSpec:
    name: str
    kind: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class RunSpec:
    controller: ControllerSpec
    pattern: OdPattern
    level: int
    seed: int

    @property
    def demand_id(self) -> str:
        return f"{self.pattern.name}_{self.level:05d}/seed_{self.seed:04d}"

    @property
    def run_id(self) -> str:
        return f"{self.controller.name}/{self.demand_id}"


@dataclass(frozen=True)
class ExperimentPlan:
    id: str
    corridor: str
    timeline: Timeline
    queue_reach_m: float
    time_to_teleport_s: float
    gateway_weight: Mapping[str, float]
    signal_timing: SignalTiming
    runs: tuple[RunSpec, ...]


def _unique(values: list, label: str) -> list:
    if not values or len({json.dumps(v, sort_keys=True) for v in values}) != len(values):
        raise PlanError(f"{label} must be a non-empty list without duplicates")
    return values


def load_plan(path: str | Path) -> ExperimentPlan:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    try:
        if raw["demand"]["observed"] is not False:
            raise PlanError("demand.observed must be false: no observed counts exist")
        controllers = [
            ControllerSpec(c["name"], c["kind"], dict(c.get("parameters") or {}))
            for c in raw["controllers"]
        ]
        patterns = [
            OdPattern(name, {str(k): float(v) for k, v in (pairs or {}).items()})
            for name, pairs in raw["demand"]["patterns"].items()
        ]
        levels = _unique([int(v) for v in raw["demand"]["levels_veh_h"]], "levels_veh_h")
        seeds = _unique([int(v) for v in raw["seeds"]], "seeds")
        plan_id, corridor = raw["id"], raw["corridor"]
        timeline = Timeline(**{k: int(v) for k, v in raw["timeline"].items()})
        timing = SignalTiming(**raw["signal_timing"])
        queue_reach = float(raw["queue_reach_m"])
        teleport = float(raw["time_to_teleport_s"])
        weights = {str(k): float(v) for k, v in raw["demand"]["gateway_weight"].items()}
    except SignalError as exc:
        raise PlanError(f"bad signal_timing in {path}: {exc}") from exc
    except (KeyError, TypeError, AttributeError) as exc:
        raise PlanError(f"incomplete experiment config {path}: {exc!r}") from exc
    _unique([c.name for c in controllers], "controllers")
    for name in [plan_id, *(c.name for c in controllers), *(p.name for p in patterns)]:
        if not _NAME.match(name):
            raise PlanError(f"names may use a-z, 0-9 and _ only: {name!r}")
    for controller in controllers:
        if controller.kind not in CONTROLLERS:
            raise PlanError(f"unknown controller kind {controller.kind!r}")
    if not patterns or min(levels) <= 0 or min(weights.values(), default=0) <= 0:
        raise PlanError("patterns, levels and gateway weights must be present and positive")
    runs = tuple(
        RunSpec(c, p, level, seed)
        for p in patterns
        for level in levels
        for seed in seeds
        for c in controllers
    )
    return ExperimentPlan(
        plan_id, corridor, timeline, queue_reach, teleport, weights, timing, runs
    )


def fingerprint(plan: ExperimentPlan, run: RunSpec, *, net_sha256: str, code_sha256: str) -> str:
    """Identity of a run's inputs; a stored result is reused only if it matches."""
    payload = {
        "net": net_sha256,
        "code": code_sha256,
        "timeline": [plan.timeline.warmup_s, plan.timeline.measure_s, plan.timeline.drain_s],
        "signal_timing": vars(plan.signal_timing),
        "queue_reach_m": plan.queue_reach_m,
        "time_to_teleport_s": plan.time_to_teleport_s,
        "gateway_weight": dict(plan.gateway_weight),
        "controller": [run.controller.kind, dict(run.controller.parameters)],
        "pattern": dict(run.pattern.multipliers),
        "pattern_name": run.pattern.name,
        "level": run.level,
        "seed": run.seed,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


__all__ = [
    "ControllerSpec",
    "ExperimentPlan",
    "PlanError",
    "RunSpec",
    "fingerprint",
    "load_plan",
]
