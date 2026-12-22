"""Controller settings, grid extension and selection for R1."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from itertools import product
from typing import Any, Mapping, Sequence

FAMILIES = ("fixed_time", "coordinated", "webster", "actuated", "max_pressure")
SHORT = {"cycle_s": "c", "saturation_flow": "s", "max_cycle_s": "m", "max_green_s": "g",
         "gap_s": "p", "interval_s": "i"}
S8_VALUES = {
    "fixed_time": {"cycle_s": 70}, "coordinated": {"cycle_s": 70},
    "webster": {"saturation_flow": 1600, "max_cycle_s": 150},
    "actuated": {"max_green_s": 60, "gap_s": 3}, "max_pressure": {"interval_s": 20},
}


@dataclass(frozen=True)
class Setting:
    """One family with one value per tuned axis. Everything else stays at S8."""

    family: str
    values: tuple[tuple[str, int], ...]

    @property
    def id(self) -> str:
        return self.family + "_" + "_".join(f"{SHORT[k]}{v}" for k, v in self.values)

    def __getitem__(self, axis: str) -> int:
        return dict(self.values)[axis]

    def controller(self, frozen: Mapping[str, Any], min_green_s: int, max_green_s: int,
                   ) -> tuple[dict[str, Any], int]:
        """Controller parameters and the maximum green, from the frozen S8 parameters."""
        v, p = dict(self.values), dict(frozen)
        if self.family in ("fixed_time", "coordinated"):
            p["default_cycle_s"] = v["cycle_s"]
        elif self.family == "webster":
            p["saturation_flow_veh_h_lane"] = v["saturation_flow"]
            p["max_cycle_s"] = v["max_cycle_s"]
        elif self.family == "actuated":
            p["max_gap_s"] = v["gap_s"]
            max_green_s = v["max_green_s"]
        else:
            p["decision_interval_s"] = v["interval_s"]
        if max_green_s < min_green_s:
            raise ValueError(f"{self.id}: maximum green is below the minimum")
        return p, max_green_s


def make(family: str, values: Mapping[str, int]) -> Setting:
    return Setting(family, tuple(values.items()))


def s8_setting(family: str) -> Setting:
    return make(family, S8_VALUES[family])


def expand(family: str, axes: Mapping[str, Sequence[int]]) -> list[Setting]:
    """Full grid in table order: the first axis varies slowest."""
    return [Setting(family, tuple(zip(axes, combo))) for combo in product(*axes.values())]


def best(settings: Sequence[Setting], rows: Sequence[Mapping[str, Any]]) -> Setting:
    """Lowest total mean delay. Ties go to the first setting given.

    Every setting must have the same demands, so totals and means order alike.
    """
    totals: dict[str, Decimal] = {s.id: Decimal(0) for s in settings}
    seen: dict[str, set[str]] = {s.id: set() for s in settings}
    for row in rows:
        if row["setting"] in totals:
            if row["demand"] in seen[row["setting"]]:
                raise ValueError(f"duplicate run {row['setting']} {row['demand']}")
            seen[row["setting"]].add(row["demand"])
            totals[row["setting"]] += Decimal(str(row["mean_delay_s"]))
    demands = next(iter(seen.values()))
    if not demands or any(s != demands for s in seen.values()):
        raise ValueError("settings were not run on the same demands")
    return min(settings, key=lambda s: totals[s.id])


def edges(chosen: Setting, axes: Mapping[str, Sequence[int]]) -> dict[str, str]:
    """Axes on which the chosen value is the lowest or highest tried."""
    found = {}
    for axis, values in axes.items():
        if len(values) > 1 and chosen[axis] in (min(values), max(values)):
            found[axis] = "lower" if chosen[axis] == min(values) else "upper"
    return found


def next_axes(
    chosen: Setting, axes: Mapping[str, Sequence[int]],
    extensions: Mapping[str, Mapping[str, Sequence[int]]], rounds: Mapping[str, int],
) -> tuple[dict[str, list[int]], dict[str, str]]:
    """Extended axes and the status of every axis for the chosen setting.

    Status is ``interior``, ``limit`` (physical), ``unresolved`` (two extensions used)
    or ``extend``.
    """
    new, status = {a: list(v) for a, v in axes.items()}, {a: "interior" for a in axes}
    for axis, side in edges(chosen, axes).items():
        unused = [v for v in extensions[axis][side] if v not in axes[axis]]
        if not unused:
            exhausted = len(extensions[axis][side]) >= 2 and not _is_limit(axis, chosen[axis])
            status[axis] = "unresolved" if exhausted else "limit"
        elif rounds.get(axis, 0) >= 2:
            status[axis] = "unresolved"
        else:
            status[axis] = "extend"
            new[axis] = [unused[0], *new[axis]] if side == "lower" else [*new[axis], unused[0]]
    return new, status


def _is_limit(axis: str, value: int) -> bool:
    """Values the simulation cannot go below: 1 s decisions and gaps, 44 s cycles."""
    return (axis, value) in {("interval_s", 1), ("gap_s", 1), ("cycle_s", 44)}


__all__ = ["FAMILIES", "S8_VALUES", "Setting", "best", "edges", "expand", "make", "next_axes",
           "s8_setting"]
