"""SUMO environment and compatibility assessment.

This module **probes** the environment; it never installs anything. Installing
SUMO is a large download and is deliberately left to the operator.

The distinction it records is the one that keeps Stage 3 honest:

* tools present and supported  -> conversion may be attempted,
* tools absent                -> conversion output can still be written but any
  simulation must be reported as ``NOT_RUN``,
* tools present but unsupported -> refuse rather than guess.

No claimed capability is derived from a file existing on disk; every tool is
resolved through ``PATH`` and its version is parsed from its own output.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STATUS_AVAILABLE = "AVAILABLE"
STATUS_NOT_AVAILABLE = "NOT_AVAILABLE"
STATUS_UNSUPPORTED_VERSION = "UNSUPPORTED_VERSION"

TOOL_SUMO = "sumo"
TOOL_NETCONVERT = "netconvert"
TOOL_DUAROUTER = "duarouter"
TOOL_SUMO_GUI = "sumo-gui"
REQUIRED_TOOLS = (TOOL_SUMO, TOOL_NETCONVERT)

#: SUMO 1.x is the supported line. A major version outside this tuple is refused
#: rather than assumed compatible.
SUPPORTED_MAJOR_VERSIONS = (1,)

_VERSION_PATTERN = re.compile(r"(\d+)\.(\d+)\.(\d+)")


class SimulatorUnavailable(RuntimeError):
    """Raised when a requested simulation cannot be run in this environment."""


@dataclass(frozen=True)
class ToolAvailability:
    """What was found for one executable, and how it was determined."""

    name: str
    path: str | None
    version: str | None
    status: str

    def __post_init__(self) -> None:
        if self.status not in (STATUS_AVAILABLE, STATUS_NOT_AVAILABLE):
            raise ValueError(
                f"tool status must be {STATUS_AVAILABLE} or {STATUS_NOT_AVAILABLE}"
            )
        if self.status == STATUS_AVAILABLE and self.path is None:
            raise ValueError("an available tool must record its resolved path")
        if self.status == STATUS_NOT_AVAILABLE and self.path is not None:
            raise ValueError("an unavailable tool must not record a path")

    @property
    def is_available(self) -> bool:
        return self.status == STATUS_AVAILABLE

    @property
    def major_version(self) -> int | None:
        if not self.version:
            return None
        match = _VERSION_PATTERN.search(self.version)
        return int(match.group(1)) if match else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "version": self.version,
            "status": self.status,
        }


@dataclass(frozen=True)
class SimulatorCompatibility:
    """The environment's readiness for SUMO conversion and simulation."""

    status: str
    tools: tuple[ToolAvailability, ...]
    sumo_home: str | None
    python_version: str
    platform: str
    simulation_available: bool
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.status not in (
            STATUS_AVAILABLE,
            STATUS_NOT_AVAILABLE,
            STATUS_UNSUPPORTED_VERSION,
        ):
            raise ValueError("unsupported compatibility status")
        if self.simulation_available and self.status != STATUS_AVAILABLE:
            raise ValueError(
                "simulation cannot be available unless the environment is supported"
            )

    def tool(self, name: str) -> ToolAvailability | None:
        return next((item for item in self.tools if item.name == name), None)

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "tools": {item.name: item.as_dict() for item in self.tools},
            "sumo_home": self.sumo_home,
            "python_version": self.python_version,
            "platform": self.platform,
            "simulation_available": self.simulation_available,
            "notes": list(self.notes),
        }


def _tool_version(executable: Path, *, timeout: float) -> str | None:
    """Parse the version from a tool's own ``--version`` output."""
    try:
        completed = subprocess.run(
            [str(executable), "--version"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    for line in (completed.stdout or "").splitlines():
        if line.strip():
            match = _VERSION_PATTERN.search(line)
            return match.group(0) if match else line.strip()
    return None


def probe_tool(name: str, *, timeout: float = 5.0) -> ToolAvailability:
    """Resolve one executable on ``PATH`` and read its version."""
    resolved = shutil.which(name)
    if resolved is None:
        return ToolAvailability(name=name, path=None, version=None, status=STATUS_NOT_AVAILABLE)
    version = _tool_version(Path(resolved), timeout=timeout)
    return ToolAvailability(name=name, path=resolved, version=version, status=STATUS_AVAILABLE)


def probe_environment(*, timeout: float = 5.0) -> SimulatorCompatibility:
    """Assess the local environment without installing or downloading anything."""
    tools = tuple(probe_tool(name, timeout=timeout) for name in (*REQUIRED_TOOLS, TOOL_DUAROUTER))
    notes: list[str] = []

    missing = [item.name for item in tools if not item.is_available and item.name in REQUIRED_TOOLS]
    if missing:
        notes.append(
            "missing required SUMO tool(s): "
            + ", ".join(missing)
            + "; simulation must be reported as NOT_RUN"
        )
        return SimulatorCompatibility(
            status=STATUS_NOT_AVAILABLE,
            tools=tools,
            sumo_home=_sumo_home(),
            python_version=sys.version.split()[0],
            platform=platform.platform(),
            simulation_available=False,
            notes=tuple(notes),
        )

    unsupported = [
        item.name
        for item in tools
        if item.is_available
        and item.major_version is not None
        and item.major_version not in SUPPORTED_MAJOR_VERSIONS
    ]
    if unsupported:
        notes.append(
            "unsupported SUMO major version for: "
            + ", ".join(unsupported)
            + f"; supported majors are {SUPPORTED_MAJOR_VERSIONS}"
        )
        return SimulatorCompatibility(
            status=STATUS_UNSUPPORTED_VERSION,
            tools=tools,
            sumo_home=_sumo_home(),
            python_version=sys.version.split()[0],
            platform=platform.platform(),
            simulation_available=False,
            notes=tuple(notes),
        )

    unknown_version = [
        item.name for item in tools if item.is_available and item.version is None
    ]
    if unknown_version:
        notes.append(
            "version could not be read for: "
            + ", ".join(unknown_version)
            + "; simulation is not claimed available"
        )

    return SimulatorCompatibility(
        status=STATUS_AVAILABLE if not unknown_version else STATUS_NOT_AVAILABLE,
        tools=tools,
        sumo_home=_sumo_home(),
        python_version=sys.version.split()[0],
        platform=platform.platform(),
        simulation_available=not unknown_version,
        notes=tuple(notes),
    )


def _sumo_home() -> str | None:
    import os

    value = os.environ.get("SUMO_HOME")
    return value or None


def require_simulation_available(compatibility: SimulatorCompatibility) -> None:
    """Raise unless the environment can actually run SUMO."""
    if compatibility.simulation_available:
        return
    raise SimulatorUnavailable(
        "SUMO simulation is not available in this environment "
        f"(status: {compatibility.status}); "
        + " ".join(compatibility.notes)
    )


__all__ = [
    "REQUIRED_TOOLS",
    "STATUS_AVAILABLE",
    "STATUS_NOT_AVAILABLE",
    "STATUS_UNSUPPORTED_VERSION",
    "SUPPORTED_MAJOR_VERSIONS",
    "SimulatorCompatibility",
    "SimulatorUnavailable",
    "ToolAvailability",
    "probe_environment",
    "probe_tool",
    "require_simulation_available",
]
