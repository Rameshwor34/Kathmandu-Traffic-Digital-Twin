"""Live TraCI -> Protocol v1 source adapter (M9).

``live_payloads`` drives a real TraCI-stepped SUMO process (via
``traffic_twin.sumo.traci_runner.iter_traci_frames``) and converts each
v0 frame to a protocol frame payload (EPSG:32645 coordinates) *as it is
produced* — no recording file in between. ``live_source_factory`` wraps
that as the `source_factory` callable `ProtocolServer` expects; each
connection gets a fresh SUMO run (v1 live sessions are single-client:
a second client re-simulates from the same seed rather than sharing a
run — deterministic, but a new process per client).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from traffic_twin.protocol.messages import convert_m7_frame
from traffic_twin.sumo.traci_runner import iter_traci_frames


def live_payloads(
    *,
    sumo_executable: str | Path,
    network_path: str | Path,
    routes_path: str | Path,
    net_offset_xy: Sequence[float],
    tripinfo_path: str | Path,
    begin: float = 0.0,
    end: float = 600.0,
    step_length: float = 1.0,
    seed: int = 42,
    frame_stride_steps: int = 5,
    stats: dict[str, Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield protocol frame payloads directly from a live TraCI run."""
    for frame in iter_traci_frames(
        sumo_executable=sumo_executable,
        network_path=network_path,
        routes_path=routes_path,
        tripinfo_path=tripinfo_path,
        begin=begin,
        end=end,
        step_length=step_length,
        seed=seed,
        frame_stride_steps=frame_stride_steps,
        stats=stats,
    ):
        yield {"type": "frame", **convert_m7_frame(frame, net_offset_xy)}


def live_source_factory(**kwargs: Any) -> Callable[[], Iterator[dict[str, Any]]]:
    """Return a ProtocolServer-compatible factory over ``live_payloads``."""

    def factory() -> Iterator[dict[str, Any]]:
        yield from live_payloads(**kwargs)

    return factory


__all__ = ["live_payloads", "live_source_factory"]
