"""Webster's optimum cycle and green splits (Webster 1958), for S7.

    C0 = (1.5 L + 5) / (1 - Y)        g_i = (C - L) y_i / Y

L is the lost time per cycle, y_i the critical flow ratio of stage i, Y their sum.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from traffic_twin.experiments.signals import GREEN


class WebsterError(ValueError):
    """Raised for flow ratios or limits Webster's method cannot use."""


@dataclass(frozen=True)
class Link:
    """One signal-controlled connection; its position is its index in the state."""

    from_edge: str
    from_lane: int
    to_edge: str


@dataclass(frozen=True)
class WebsterPlan:
    cycle_s: float
    greens_s: tuple[int, ...]
    flow_ratios: tuple[float, ...]
    oversaturated: bool


def optimum_cycle(lost_time_s: float, flow_ratio_sum: float) -> float:
    if lost_time_s <= 0 or flow_ratio_sum < 0:
        raise WebsterError("lost time must be positive and flow ratios non-negative")
    if flow_ratio_sum >= 1:
        raise WebsterError("no optimum cycle exists when the flow ratios sum to 1 or more")
    return (1.5 * lost_time_s + 5) / (1 - flow_ratio_sum)


def effective_greens(cycle_s: float, lost_time_s: float, ratios: Sequence[float]) -> list[float]:
    total = sum(ratios)
    if total <= 0:
        return [(cycle_s - lost_time_s) / len(ratios)] * len(ratios)
    return [(cycle_s - lost_time_s) * y / total for y in ratios]


def stage_flow_ratios(
    links: Sequence[Link],
    stages: Sequence[str],
    movement_flow: Mapping[tuple[str, str], float],
    *,
    saturation_flow: float,
    permitted_factor: float,
) -> list[float]:
    """Critical (largest) lane flow ratio of every stage.

    A movement's flow is split evenly over the lanes it may use. It is credited to
    the stages where it has priority (``G``), evenly if several, and to its yielding
    (``g``) stages only if it has no other; yielding flow discharges at
    ``permitted_factor`` times the saturation flow.
    """
    lanes_of: dict[tuple[str, str], set[int]] = {}
    for link in links:
        lanes_of.setdefault((link.from_edge, link.to_edge), set()).add(link.from_lane)
    load: list[dict[tuple[str, int], float]] = [{} for _ in stages]
    for movement, lanes in lanes_of.items():
        flow = movement_flow.get(movement, 0.0) / len(lanes)
        for lane in lanes:
            own = [
                i for i, k in enumerate(links)
                if (k.from_edge, k.to_edge) == movement and k.from_lane == lane
            ]
            protected = [s for s, state in enumerate(stages) if any(state[i] == "G" for i in own)]
            yielding = [s for s, state in enumerate(stages) if any(state[i] in GREEN for i in own)]
            served = protected or yielding
            if not served:
                if flow > 0:
                    raise WebsterError(f"movement {movement} is never green")
                continue
            rate = saturation_flow * (1.0 if protected else permitted_factor)
            for s in served:
                key = (movement[0], lane)
                load[s][key] = load[s].get(key, 0.0) + flow / len(served) / rate
    return [max(item.values(), default=0.0) for item in load]


def plan(
    ratios: Sequence[float],
    *,
    clearance_s: int,
    min_green_s: int,
    max_cycle_s: int,
    saturation_limit: float = 0.95,
) -> WebsterPlan:
    """Whole-second greens, at least ``min_green_s`` each, within ``max_cycle_s``."""
    count = len(ratios)
    lost = float(count * clearance_s)
    shortest = lost + count * min_green_s
    if shortest > max_cycle_s:
        raise WebsterError("the maximum cycle cannot hold every minimum green")
    total = sum(ratios)
    oversaturated = total >= saturation_limit
    cycle = float(max_cycle_s) if oversaturated else optimum_cycle(lost, total)
    cycle = min(max(cycle, shortest), float(max_cycle_s))
    # Give short stages the minimum and share the rest in proportion.
    fixed: set[int] = set()
    while True:
        free = [i for i in range(count) if i not in fixed]
        room = cycle - lost - min_green_s * len(fixed)
        weight = sum(ratios[i] for i in free)
        greens = [float(min_green_s)] * count
        for i in free:
            greens[i] = room * ratios[i] / weight if weight > 0 else room / len(free)
        short = {i for i in free if greens[i] < min_green_s}
        if not short:
            break
        fixed |= short
    # Largest remainder: whole seconds that still add up to the rounded-down cycle.
    whole_list = [int(g + 1e-9) for g in greens]
    spare = int(cycle + 1e-9) - int(lost) - sum(whole_list)
    for i in sorted(range(count), key=lambda i: (whole_list[i] - greens[i], i))[:spare]:
        whole_list[i] += 1
    whole = tuple(whole_list)
    return WebsterPlan(round(lost + sum(whole), 3), whole, tuple(ratios), oversaturated)


__all__ = [
    "Link",
    "WebsterError",
    "WebsterPlan",
    "effective_greens",
    "optimum_cycle",
    "plan",
    "stage_flow_ratios",
]
