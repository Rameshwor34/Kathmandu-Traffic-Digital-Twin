"""Interface between the experiment runner and signal controllers (S6).

S7 adds the real baselines (fixed-time, Webster, actuated, max-pressure). S6
ships only ``net_program``, which leaves netconvert's placeholder timings in
place, so that the harness can be exercised end to end.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Protocol, Sequence


class Controller(Protocol):
    """Drives the corridor's signals through a TraCI connection."""

    def start(self, conn: Any, signals: Sequence[str]) -> None:
        """Called once, before the first simulation step."""

    def step(self, conn: Any, time_s: float) -> None:
        """Called after every simulation step."""


class NetProgramController:
    """Keep the static programs written in the network file (placeholders)."""

    def start(self, conn: Any, signals: Sequence[str]) -> None:
        missing = set(signals) - set(conn.trafficlight.getIDList())
        if missing:
            raise ValueError(f"signals not in the simulation: {sorted(missing)}")

    def step(self, conn: Any, time_s: float) -> None:
        return None


CONTROLLERS: dict[str, Callable[[Mapping[str, Any]], Controller]] = {
    "net_program": lambda parameters: NetProgramController(),
}


def make_controller(kind: str, parameters: Mapping[str, Any] | None = None) -> Controller:
    try:
        factory = CONTROLLERS[kind]
    except KeyError:
        raise ValueError(f"unknown controller {kind!r}; known: {sorted(CONTROLLERS)}") from None
    return factory(dict(parameters or {}))


__all__ = ["CONTROLLERS", "Controller", "NetProgramController", "make_controller"]
