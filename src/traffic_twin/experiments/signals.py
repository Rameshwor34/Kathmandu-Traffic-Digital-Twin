"""Stages, clearance and safety checks shared by every signal controller (S7).

A *stage* is a set of links that are green together, written as a SUMO state
string. All controllers use the green phases of the network's own program, so
they differ only in WHEN they serve a stage. Between two stages every link that
loses green shows yellow, then everything that is not green in both stages is red
for the all-red time.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Sequence

GREEN = frozenset("Gg")


class SignalError(ValueError):
    """Raised when stages or timings are unusable."""


@dataclass(frozen=True)
class SignalTiming:
    """Whole seconds, because the simulation advances in 1 s steps."""

    yellow_s: int
    all_red_s: int
    min_green_s: int
    max_green_s: int

    def __post_init__(self) -> None:
        values = (self.yellow_s, self.all_red_s, self.min_green_s, self.max_green_s)
        if any(not isinstance(v, int) or isinstance(v, bool) for v in values):
            raise SignalError("signal timings must be whole seconds")
        if self.yellow_s < 1 or self.all_red_s < 0 or not 1 <= self.min_green_s <= self.max_green_s:
            raise SignalError("need yellow >= 1, all-red >= 0 and 1 <= min green <= max green")

    @property
    def clearance_s(self) -> int:
        return self.yellow_s + self.all_red_s


def stages_from_program(phases: Sequence[tuple[float, str]]) -> list[tuple[str, float]]:
    """(state, duration) of every phase that shows green and no yellow."""
    stages = [(s, d) for d, s in phases if "y" not in s.lower() and GREEN & set(s)]
    if len(stages) < 2:
        raise SignalError("a controller needs at least two green stages")
    if len({s for s, _ in stages}) != len(stages):
        raise SignalError("the program repeats a stage")
    return stages


def clearance_states(current: str, following: str) -> tuple[str, str]:
    """(yellow state, all-red state) between two stages."""
    if len(current) != len(following):
        raise SignalError("stages differ in length")
    yellow = "".join(
        ("y" if b not in GREEN else a) if a in GREEN else "r" for a, b in zip(current, following)
    )
    red = "".join(b if a in GREEN and b in GREEN else "r" for a, b in zip(current, following))
    return yellow, red


class StageDriver:
    """Shows stages on one signal and inserts clearance; enforces minimum green."""

    def __init__(self, signal: str, stages: Sequence[str], timing: SignalTiming) -> None:
        self.signal, self.stages, self.timing = signal, list(stages), timing
        self.stage = 0
        self.green_s = 0
        self._target: int | None = None
        self._clearing = 0

    def start(self, conn: Any) -> None:
        conn.trafficlight.setRedYellowGreenState(self.signal, self.stages[self.stage])

    @property
    def ready(self) -> bool:
        """True when a new stage may be requested."""
        return self._target is None and self.green_s >= self.timing.min_green_s

    def request(self, stage: int) -> None:
        if not self.ready:
            raise SignalError(f"{self.signal}: stage change requested before minimum green")
        if not 0 <= stage < len(self.stages):
            raise SignalError(f"{self.signal}: no stage {stage}")
        if stage != self.stage:
            self._target, self._clearing = stage, 0

    def tick(self, conn: Any) -> None:
        """Advance one second. Call once per step, before asking ``ready``."""
        if self._target is None:
            self.green_s += 1
            return
        self._clearing += 1
        if self._clearing > self.timing.clearance_s:
            self.stage, self._target, self.green_s = self._target, None, 1

    def show(self, conn: Any) -> None:
        """Send the state for the next simulated second."""
        if self._target is None:
            return
        yellow, red = clearance_states(self.stages[self.stage], self.stages[self._target])
        if self._clearing < self.timing.yellow_s:
            state = yellow
        elif self._clearing < self.timing.clearance_s:
            state = red
        else:
            state = self.stages[self._target]
        conn.trafficlight.setRedYellowGreenState(self.signal, state)


class SafetyMonitor:
    """Watches the lights SUMO actually showed, independently of the controller.

    ``violations``: a link turned red without yellow, its yellow or its green was
    too short, or yellow turned back to green. ``short_all_red``: a link turned
    green less than the all-red time after a yellow ended.
    """

    def __init__(self, timing: SignalTiming) -> None:
        self.timing = timing
        self.violations: Counter[str] = Counter()
        self.short_all_red = 0
        self.stage_starts: Counter[str] = Counter()
        self._last: dict[str, str] = {}
        self._held: dict[str, list[int | None]] = {}
        self._since_yellow: dict[str, int | None] = {}

    def observe(self, signal: str, state: str) -> None:
        kinds = "".join("G" if c in GREEN else "y" if c in "yY" else "r" for c in state)
        previous = self._last.get(signal)
        self._last[signal] = kinds
        if previous is None:
            # The first interval began before the first observation: unknown length.
            self._held[signal] = [None] * len(kinds)
            self._since_yellow[signal] = None
            return
        held = self._held[signal]
        new_green = False
        for i, (old, new) in enumerate(zip(previous, kinds)):
            if old == new:
                if held[i] is not None:
                    held[i] += 1
                continue
            length = held[i]
            if old == "G" and new == "r":
                self.violations["red_without_yellow"] += 1
            if old == "G" and length is not None and length < self.timing.min_green_s:
                self.violations["short_green"] += 1
            if old == "y" and length is not None and length < self.timing.yellow_s:
                self.violations["short_yellow"] += 1
            if old == "y" and new == "G":
                self.violations["yellow_to_green"] += 1
            if old == "r" and new == "G":
                new_green = True
            held[i] = 1
        if "y" in previous and "y" not in kinds:
            self._since_yellow[signal] = 0
        gap = self._since_yellow[signal]
        if new_green:
            self.stage_starts[signal] += 1
            if gap is not None and gap < self.timing.all_red_s:
                self.short_all_red += 1
        if gap is not None:
            self._since_yellow[signal] = gap + 1


__all__ = [
    "SafetyMonitor",
    "SignalError",
    "SignalTiming",
    "StageDriver",
    "clearance_states",
    "stages_from_program",
]
