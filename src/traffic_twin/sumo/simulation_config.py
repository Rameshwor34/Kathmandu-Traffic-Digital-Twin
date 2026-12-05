"""Reproducible SUMO simulation configuration.

A configuration pins everything that can change a result: the network file, the
demand file, the simulated window, the step length, the random seed and the output
files. It also carries the ids of the artifacts it was built from and a fingerprint
over its own canonical form, so two runs can be shown to share a configuration
before either is compared.
"""

from __future__ import annotations

import hashlib
import json
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from traffic_twin.sumo.writer import atomic_write_text

DEFAULT_STEP_LENGTH = 1.0
DEFAULT_TIMEOUT_SECONDS = 600.0
SUPPORTED_STEP_LENGTHS = (0.1, 0.2, 0.25, 0.5, 1.0)


class SimulationConfigError(ValueError):
    """Raised when a simulation configuration is unusable."""


@dataclass(frozen=True)
class SimulationConfig:
    """Everything needed to repeat one simulation run."""

    network_path: Path
    routes_path: Path
    begin: float = 0.0
    end: float = 3600.0
    step_length: float = DEFAULT_STEP_LENGTH
    seed: int = 0
    scenario_id: str = "unnamed"
    outputs: Mapping[str, str] = field(
        default_factory=lambda: {"tripinfo-output": "tripinfo.xml"}
    )
    provenance: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "network_path", Path(self.network_path))
        object.__setattr__(self, "routes_path", Path(self.routes_path))
        if self.end <= self.begin:
            raise SimulationConfigError("simulation end must be after begin")
        if not math.isfinite(self.step_length) or self.step_length <= 0:
            raise SimulationConfigError("step length must be finite and positive")
        if self.step_length not in SUPPORTED_STEP_LENGTHS:
            raise SimulationConfigError(
                f"step length {self.step_length} is not one of the supported values "
                f"{SUPPORTED_STEP_LENGTHS}"
            )
        if not isinstance(self.seed, int):
            raise SimulationConfigError("the random seed must be an integer")
        if not self.outputs:
            raise SimulationConfigError("at least one output must be configured")
        for key, value in self.outputs.items():
            if not key or not value:
                raise SimulationConfigError("output keys and paths must be non-empty")

    @property
    def duration(self) -> float:
        return self.end - self.begin

    def as_dict(self) -> dict[str, Any]:
        return {
            "network_path": str(self.network_path),
            "routes_path": str(self.routes_path),
            "begin": self.begin,
            "end": self.end,
            "step_length": self.step_length,
            "seed": self.seed,
            "scenario_id": self.scenario_id,
            "outputs": {key: self.outputs[key] for key in sorted(self.outputs)},
            "provenance": {str(key): self.provenance[key] for key in sorted(self.provenance)},
        }

    def fingerprint(self) -> str:
        """SHA-256 over the canonical configuration, excluding provenance notes."""
        payload = {
            "network": str(self.network_path),
            "routes": str(self.routes_path),
            "begin": self.begin,
            "end": self.end,
            "step_length": self.step_length,
            "seed": self.seed,
            "scenario_id": self.scenario_id,
            "outputs": {key: self.outputs[key] for key in sorted(self.outputs)},
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def require_inputs(self) -> None:
        """Raise unless both input files exist."""
        for label, path in (("network", self.network_path), ("routes", self.routes_path)):
            if not path.is_file():
                raise SimulationConfigError(f"{label} file does not exist: {path}")

    def render_config_xml(self) -> str:
        """Render a ``.sumocfg`` document."""
        root = ET.Element("configuration")
        sections = {
            "input": {
                "net-file": str(self.network_path),
                "route-files": str(self.routes_path),
            },
            "time": {
                "begin": f"{self.begin:g}",
                "end": f"{self.end:g}",
                "step-length": f"{self.step_length:g}",
            },
            "processing": {"seed": str(self.seed)},
            "output": {key: value for key, value in sorted(self.outputs.items())},
            "report": {"no-step-log": "true", "duration-log.statistics": "true"},
        }
        for name, values in sections.items():
            section = ET.SubElement(root, name)
            for key, value in values.items():
                ET.SubElement(section, key, {"value": value})
        ET.indent(root, space="    ")
        return ET.tostring(root, encoding="unicode") + "\n"

    def write_config(self, path: Path, *, overwrite: bool = False) -> Path:
        return atomic_write_text(Path(path), self.render_config_xml(), overwrite=overwrite)


__all__ = [
    "DEFAULT_STEP_LENGTH",
    "DEFAULT_TIMEOUT_SECONDS",
    "SUPPORTED_STEP_LENGTHS",
    "SimulationConfig",
    "SimulationConfigError",
]
