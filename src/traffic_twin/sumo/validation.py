"""Structural validation of generated SUMO network XML.

This is **XML-level validation**: it parses the file we produced and checks that its
references, identifiers, lane indices, phases and numbers are consistent with each
other and with the schema SUMO expects.

It is not `netconvert`/`sumo` validation. SUMO is not installed in this
environment, so no simulator has parsed these files, and every report says so in
`statements` rather than leaving the distinction to the reader.
"""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALID = "VALID"
INVALID = "INVALID"

STATEMENTS = (
    "Validation is XML-structural only: element references, identifiers, lane "
    "indices, signal phase lengths and numeric fields.",
    "No SUMO binary has parsed this file. netconvert/sumo validation requires SUMO "
    "to be installed and was not performed.",
)


@dataclass(frozen=True)
class ValidationIssue:
    severity: str
    code: str
    message: str
    context: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.severity not in ("error", "warning"):
            raise ValueError("severity must be error or warning")

    def as_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "context": dict(self.context),
        }


@dataclass(frozen=True)
class ValidationReport:
    status: str
    checks_run: tuple[str, ...]
    issues: tuple[ValidationIssue, ...]
    statements: tuple[str, ...] = STATEMENTS

    @property
    def errors(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")

    @property
    def is_valid(self) -> bool:
        return self.status == VALID

    def assert_valid(self) -> None:
        if not self.is_valid:
            details = "; ".join(issue.message for issue in self.errors)
            raise NetworkValidationError(f"converted network is invalid: {details}")

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "checks_run": list(self.checks_run),
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "issues": [issue.as_dict() for issue in self.issues],
            "statements": list(self.statements),
        }


class NetworkValidationError(ValueError):
    """Raised when a converted network fails structural validation."""


def _positive(number: str | None) -> bool:
    try:
        value = float(number)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return math.isfinite(value) and value > 0


def validate_network_xml(path: Path) -> ValidationReport:
    """Parse a network file and check its structure."""
    target = Path(path)
    issues: list[ValidationIssue] = []
    checks: list[str] = []

    if not target.is_file():
        return ValidationReport(
            status=INVALID,
            checks_run=("file_exists",),
            issues=(
                ValidationIssue(
                    severity="error",
                    code="file_missing",
                    message=f"network file does not exist: {target}",
                ),
            ),
        )

    checks.append("xml_parses")
    try:
        root = ET.parse(target).getroot()
    except ET.ParseError as exc:
        return ValidationReport(
            status=INVALID,
            checks_run=tuple(checks),
            issues=(
                ValidationIssue(
                    severity="error",
                    code="xml_parse_error",
                    message=f"network file is not well-formed XML: {exc}",
                ),
            ),
        )

    checks.append("root_element")
    if root.tag != "net":
        issues.append(
            ValidationIssue(
                severity="error",
                code="root_element",
                message=f"root element must be <net>, found <{root.tag}>",
            )
        )

    checks.append("location_bounds")
    location = root.find("location")
    if location is None:
        issues.append(
            ValidationIssue(
                severity="error", code="missing_location", message="<location> is missing"
            )
        )

    checks.append("unique_ids")
    junction_ids = [element.get("id") for element in root.findall("junction")]
    edge_ids = [element.get("id") for element in root.findall("edge")]
    for label, identifiers in (("junction", junction_ids), ("edge", edge_ids)):
        duplicates = sorted(
            {value for value in identifiers if identifiers.count(value) > 1}
        )
        if duplicates:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="duplicate_id",
                    message=f"duplicate {label} id(s): {', '.join(map(str, duplicates))}",
                )
            )
    if any(identifier in (None, "") for identifier in junction_ids + edge_ids):
        issues.append(
            ValidationIssue(
                severity="error", code="missing_id", message="an element has an empty id"
            )
        )

    checks.append("junction_coordinates")
    known_junctions = set(junction_ids)
    for junction in root.findall("junction"):
        for axis in ("x", "y"):
            try:
                if not math.isfinite(float(junction.get(axis))):  # type: ignore[arg-type]
                    raise ValueError
            except (TypeError, ValueError):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_coordinate",
                        message=f"junction {junction.get('id')} has no finite {axis}",
                        context={"axis": axis},
                    )
                )

    checks.append("edge_endpoints")
    for edge in root.findall("edge"):
        for endpoint in ("from", "to"):
            value = edge.get(endpoint)
            if value not in known_junctions:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="unknown_junction_reference",
                        message=(
                            f"edge {edge.get('id')} {endpoint}={value} does not name a "
                            "junction in this file"
                        ),
                        context={"endpoint": endpoint, "junction": str(value)},
                    )
                )

    checks.append("lane_indices")
    lane_ids: dict[str, dict[int, str]] = {}
    for edge in root.findall("edge"):
        edge_id = edge.get("id") or ""
        lanes = edge.findall("lane")
        if not lanes:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="edge_without_lanes",
                    message=f"edge {edge_id} has no lanes",
                )
            )
            continue
        indices = []
        for lane in lanes:
            try:
                indices.append(int(lane.get("index")))  # type: ignore[arg-type]
            except (TypeError, ValueError):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_lane_index",
                        message=f"edge {edge_id} has a non-integer lane index",
                    )
                )
            lane_ids.setdefault(edge_id, {})[indices[-1] if indices else -1] = lane.get("id") or ""
            if not _positive(lane.get("length")):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_lane_length",
                        message=f"lane {lane.get('id')} length must be finite and positive",
                    )
                )
            if not _positive(lane.get("speed")):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_lane_speed",
                        message=f"lane {lane.get('id')} speed must be finite and positive",
                    )
                )
        if sorted(indices) != list(range(len(indices))):
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="lane_index_sequence",
                    message=f"edge {edge_id} lane indices must be 0..n-1",
                    context={"indices": sorted(indices)},
                )
            )

    checks.append("connection_references")
    known_edges = set(edge_ids)
    edge_by_id = {element.get("id"): element for element in root.findall("edge")}
    connections_by_junction: dict[str, int] = {}
    for connection in root.findall("connection"):
        source = connection.get("from") or ""
        destination = connection.get("to") or ""
        if source not in known_edges or destination not in known_edges:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="unknown_edge_reference",
                    message=f"connection {source} -> {destination} names an unknown edge",
                )
            )
            continue
        for edge_id, key in ((source, "fromLane"), (destination, "toLane")):
            try:
                index = int(connection.get(key))  # type: ignore[arg-type]
            except (TypeError, ValueError):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_connection_lane",
                        message=f"connection {source}->{destination} has a non-integer {key}",
                    )
                )
                continue
            if index not in lane_ids.get(edge_id, {}):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="missing_connection_lane",
                        message=(
                            f"connection {source}->{destination} references lane "
                            f"{index} which edge {edge_id} does not have"
                        ),
                    )
                )
        edge_from = edge_by_id.get(source)
        junction = edge_from.get("to") if edge_from is not None else None
        if junction:
            connections_by_junction[junction] = connections_by_junction.get(junction, 0) + 1

    checks.append("signal_programs")
    for logic in root.findall("tlLogic"):
        light_id = logic.get("id")
        if light_id not in known_junctions:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="unknown_signal_junction",
                    message=f"tlLogic {light_id} does not name a junction in this file",
                )
            )
            continue
        phases = logic.findall("phase")
        if not phases:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="signal_without_phases",
                    message=(
                        f"tlLogic {light_id} has no phases; the junction is marked "
                        "signal-controlled but no program exists"
                    ),
                )
            )
        expected = connections_by_junction.get(light_id or "", 0)
        for phase in phases:
            if not _positive(phase.get("duration")):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="invalid_phase_duration",
                        message=f"tlLogic {light_id} has a non-positive phase duration",
                    )
                )
            state = phase.get("state") or ""
            if not state:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="empty_phase_state",
                        message=f"tlLogic {light_id} has an empty phase state",
                    )
                )
            elif expected and len(state) != expected:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="phase_state_length",
                        message=(
                            f"tlLogic {light_id} state length {len(state)} does not "
                            f"match its {expected} controlled links"
                        ),
                    )
                )

    status = INVALID if any(issue.severity == "error" for issue in issues) else VALID
    return ValidationReport(status=status, checks_run=tuple(checks), issues=tuple(issues))


__all__ = [
    "INVALID",
    "STATEMENTS",
    "VALID",
    "NetworkValidationError",
    "ValidationIssue",
    "ValidationReport",
    "validate_network_xml",
]
