"""Explicit lane-count and speed modelling policy.

OSM lane and speed tags are sparse. The pipeline therefore has three sources for a
value, and every decision records which one was used:

* ``observed`` — read from an OSM tag on that edge,
* ``default``  — a configured per-class default,
* ``assumed``  — a fallback when neither is available.

A default is **never** presented as an observed property of the road. The policy is
a plain dataclass so it can be serialized into a conversion report and changed
without touching conversion code.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

LANES_OBSERVED = "observed"
LANES_DEFAULT = "default"
LANES_ASSUMED = "assumed"

#: Configured defaults, one lane per direction unless stated otherwise. These are
#: modelling choices, not measurements.
DEFAULT_LANES_BY_CLASS: Mapping[str, int] = {
    "motorway": 2,
    "motorway_link": 1,
    "trunk": 2,
    "trunk_link": 1,
    "primary": 2,
    "primary_link": 1,
    "secondary": 1,
    "secondary_link": 1,
    "tertiary": 1,
    "tertiary_link": 1,
    "unclassified": 1,
    "residential": 1,
    "living_street": 1,
    "service": 1,
    "track": 1,
    "road": 1,
}

#: Configured speed defaults in km/h, also modelling choices. Kept equal to
#: configs/sumo/kathmandu_net.yaml (a test compares them).
DEFAULT_SPEED_KMH_BY_CLASS: Mapping[str, float] = {
    "motorway": 80.0,
    "motorway_link": 50.0,
    "trunk": 50.0,
    "trunk_link": 40.0,
    "primary": 50.0,
    "primary_link": 40.0,
    "secondary": 40.0,
    "secondary_link": 30.0,
    "tertiary": 30.0,
    "tertiary_link": 30.0,
    "unclassified": 30.0,
    "residential": 30.0,
    "living_street": 20.0,
    "service": 20.0,
    "track": 20.0,
    "road": 30.0,
}

FALLBACK_LANES = 1
FALLBACK_SPEED_KMH = 30.0

MAX_LANES = 6
MAX_SPEED_KMH = 130.0

_LANES_NUMBER = re.compile(r"^\s*(\d+)\s*$")
_SPEED_NUMBER = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(km/h|kmh|kph|mph)?\s*$", re.IGNORECASE)

MPH_TO_KMH = 1.609344


@dataclass(frozen=True)
class LaneSpeedPolicy:
    """Configured defaults and bounds for lane and speed modelling."""

    lanes_by_class: Mapping[str, int] = field(default_factory=lambda: dict(DEFAULT_LANES_BY_CLASS))
    speed_kmh_by_class: Mapping[str, float] = field(
        default_factory=lambda: dict(DEFAULT_SPEED_KMH_BY_CLASS)
    )
    fallback_lanes: int = FALLBACK_LANES
    fallback_speed_kmh: float = FALLBACK_SPEED_KMH

    def __post_init__(self) -> None:
        if self.fallback_lanes < 1:
            raise ValueError("fallback_lanes must be at least 1")
        if not math.isfinite(self.fallback_speed_kmh) or self.fallback_speed_kmh <= 0:
            raise ValueError("fallback_speed_kmh must be finite and positive")
        for name, value in self.lanes_by_class.items():
            if value < 1:
                raise ValueError(f"lane default for {name!r} must be at least 1")
        for name, value in self.speed_kmh_by_class.items():
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"speed default for {name!r} must be finite and positive")

    def as_dict(self) -> dict[str, Any]:
        return {
            "lanes_by_class": {key: self.lanes_by_class[key] for key in sorted(self.lanes_by_class)},
            "speed_kmh_by_class": {
                key: self.speed_kmh_by_class[key] for key in sorted(self.speed_kmh_by_class)
            },
            "fallback_lanes": self.fallback_lanes,
            "fallback_speed_kmh": self.fallback_speed_kmh,
        }


@dataclass(frozen=True)
class LaneSpeedDecision:
    """The lane count and speed chosen for one edge, with their provenance."""

    lanes: int
    speed_kmh: float
    lanes_origin: str
    speed_origin: str
    note: str | None = None

    def __post_init__(self) -> None:
        if self.lanes < 1:
            raise ValueError("a converted edge needs at least one lane")
        if self.lanes_origin not in (LANES_OBSERVED, LANES_DEFAULT, LANES_ASSUMED):
            raise ValueError("lanes_origin must be observed, default or assumed")
        if self.speed_origin not in (LANES_OBSERVED, LANES_DEFAULT, LANES_ASSUMED):
            raise ValueError("speed_origin must be observed, default or assumed")

    @property
    def speed_ms(self) -> float:
        return self.speed_kmh / 3.6

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "lanes": self.lanes,
            "speed_kmh": round(self.speed_kmh, 3),
            "lanes_origin": self.lanes_origin,
            "speed_origin": self.speed_origin,
        }
        if self.note is not None:
            payload["note"] = self.note
        return payload


def parse_lanes(value: Any) -> int | None:
    """Parse an OSM ``lanes`` tag, rejecting non-integer or out-of-range values."""
    if value is None:
        return None
    match = _LANES_NUMBER.match(str(value))
    if match is None:
        return None
    lanes = int(match.group(1))
    if lanes < 1 or lanes > MAX_LANES:
        return None
    return lanes


def parse_speed_kmh(value: Any) -> float | None:
    """Parse an OSM ``maxspeed`` tag into km/h.

    Handles a bare number, an explicit ``km/h`` suffix or ``mph``. Anything else
    (``none``, ``signals``, ``walk``, a multi-value list) returns ``None`` and is
    therefore not treated as an observed speed.
    """
    if value is None:
        return None
    match = _SPEED_NUMBER.match(str(value))
    if match is None:
        return None
    speed = float(match.group(1))
    unit = (match.group(2) or "km/h").lower()
    if unit == "mph":
        speed *= MPH_TO_KMH
    if speed <= 0 or speed > MAX_SPEED_KMH:
        return None
    return speed


def decide_lane_and_speed(
    edge_data: Mapping[str, Any],
    *,
    policy: LaneSpeedPolicy | None = None,
) -> LaneSpeedDecision:
    """Choose lane count and speed for one edge under the declared policy."""
    active = policy or LaneSpeedPolicy()
    highway = str(edge_data.get("highway") or "")

    observed_lanes = parse_lanes(edge_data.get("lanes"))
    if observed_lanes is not None:
        lanes, lanes_origin = observed_lanes, LANES_OBSERVED
    elif highway in active.lanes_by_class:
        lanes, lanes_origin = active.lanes_by_class[highway], LANES_DEFAULT
    else:
        lanes, lanes_origin = active.fallback_lanes, LANES_ASSUMED

    observed_speed = parse_speed_kmh(edge_data.get("maxspeed"))
    if observed_speed is not None:
        speed, speed_origin = observed_speed, LANES_OBSERVED
    elif highway in active.speed_kmh_by_class:
        speed, speed_origin = active.speed_kmh_by_class[highway], LANES_DEFAULT
    else:
        speed, speed_origin = active.fallback_speed_kmh, LANES_ASSUMED

    notes = []
    if lanes_origin != LANES_OBSERVED:
        notes.append(f"lane count is a {lanes_origin} value, not an observed property")
    if speed_origin != LANES_OBSERVED:
        notes.append(f"speed is a {speed_origin} value, not an observed property")

    return LaneSpeedDecision(
        lanes=lanes,
        speed_kmh=speed,
        lanes_origin=lanes_origin,
        speed_origin=speed_origin,
        note="; ".join(notes) if notes else None,
    )


__all__ = [
    "DEFAULT_LANES_BY_CLASS",
    "DEFAULT_SPEED_KMH_BY_CLASS",
    "FALLBACK_LANES",
    "FALLBACK_SPEED_KMH",
    "LANES_ASSUMED",
    "LANES_DEFAULT",
    "LANES_OBSERVED",
    "MAX_LANES",
    "MAX_SPEED_KMH",
    "LaneSpeedDecision",
    "LaneSpeedPolicy",
    "decide_lane_and_speed",
    "parse_lanes",
    "parse_speed_kmh",
]
