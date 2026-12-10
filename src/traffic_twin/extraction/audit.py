"""Tag-coverage audit and gap register for extracted OSM graphs.

Pure, deterministic functions over node/edge attribute mappings. For every
audited tag they report present / missing / malformed counts and fractions
separately for nodes and edges. A value is *malformed* when the tag is
present but fails its per-tag validator (e.g. ``lanes`` is not a positive
integer). Missing and malformed values are gaps: they are documented in the
gap register and NEVER silently imputed (project integrity rule 4).

Fractions are dimensionless values in [0, 1]; counts are whole elements.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

DEFAULT_AUDIT_TAGS: tuple[str, ...] = (
    "lanes",
    "maxspeed",
    "oneway",
    "highway",
    "junction",
    "traffic_signals",
    "turn:lanes",
    "access",
    "motor_vehicle",
    "motorcycle",
    "bridge",
    "tunnel",
    "width",
    "surface",
)

_MAX_EXAMPLES = 5


class AuditError(ValueError):
    """Raised when audit inputs are malformed."""


def _is_positive_int(value: Any) -> bool:
    """True when value parses as an integer >= 1 (e.g. lanes='2')."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return value >= 1
    if isinstance(value, float):
        return math.isfinite(value) and value >= 1 and float(value).is_integer()
    text = str(value).strip()
    try:
        return int(text) >= 1
    except ValueError:
        return False


def _is_positive_number(value: Any) -> bool:
    """True when value parses as a finite number > 0 (e.g. width='3.5', unitless metres)."""
    if isinstance(value, bool):
        return False
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return False
    return math.isfinite(number) and number > 0


def _is_maxspeed(value: Any) -> bool:
    """True for a positive speed, optionally suffixed ' km/h' or ' mph' (e.g. '50', '30 km/h')."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return math.isfinite(float(value)) and float(value) > 0
    text = str(value).strip().lower()
    for suffix in (" km/h", " mph", "km/h", "mph"):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
            break
    return _is_positive_number(text)


_ONEWAY_TRUE = {"yes", "true", "1"}
_ONEWAY_FALSE = {"no", "false", "0"}


def _is_oneway(value: Any) -> bool:
    """True for recognised OSM oneway values: yes/true/1, no/false/0, or -1 (reverse)."""
    if isinstance(value, bool):
        return True
    return str(value).strip().lower() in _ONEWAY_TRUE | _ONEWAY_FALSE | {"-1"}


def _is_nonempty(value: Any) -> bool:
    """True when the value is present and not an empty string (default validator)."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


#: Per-tag validators; tags not listed use _is_nonempty.
TAG_VALIDATORS: dict[str, Callable[[Any], bool]] = {
    "lanes": _is_positive_int,
    "maxspeed": _is_maxspeed,
    "oneway": _is_oneway,
    "width": _is_positive_number,
}


@dataclass(frozen=True)
class TagCoverage:
    """Coverage of one tag over one element scope (nodes or edges)."""

    tag: str
    scope: str  # "node" | "edge"
    total: int
    present: int
    missing: int
    malformed: int
    example_ids: tuple[str, ...] = ()

    @property
    def present_fraction(self) -> float:
        """Fraction of elements carrying the tag, in [0, 1] (0.0 when total is 0)."""
        return self.present / self.total if self.total else 0.0

    @property
    def missing_fraction(self) -> float:
        """Fraction of elements without the tag, in [0, 1] (0.0 when total is 0)."""
        return self.missing / self.total if self.total else 0.0

    @property
    def malformed_fraction(self) -> float:
        """Fraction of elements whose tag value failed validation, in [0, 1] (0.0 when total is 0)."""
        return self.malformed / self.total if self.total else 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "scope": self.scope,
            "total": self.total,
            "present": self.present,
            "missing": self.missing,
            "malformed": self.malformed,
            "present_fraction": round(self.present_fraction, 6),
            "missing_fraction": round(self.missing_fraction, 6),
            "malformed_fraction": round(self.malformed_fraction, 6),
            "example_ids": list(self.example_ids),
        }


@dataclass(frozen=True)
class AuditReport:
    """Full tag audit over one graph: node and edge coverage per tag."""

    node_count: int
    edge_count: int
    node_coverage: tuple[TagCoverage, ...]
    edge_coverage: tuple[TagCoverage, ...]
    tags: tuple[str, ...] = field(default_factory=lambda: DEFAULT_AUDIT_TAGS)

    def as_dict(self) -> dict[str, Any]:
        return {
            "node_count": self.node_count,
            "edge_count": self.edge_count,
            "tags": list(self.tags),
            "nodes": {c.tag: c.as_dict() for c in self.node_coverage},
            "edges": {c.tag: c.as_dict() for c in self.edge_coverage},
            "gap_count": len(gap_register_rows(self)),
        }


def _coverage(
    elements: Sequence[tuple[str, Mapping[str, Any]]],
    *,
    scope: str,
    tags: Sequence[str],
    validators: Mapping[str, Callable[[Any], bool]],
) -> tuple[TagCoverage, ...]:
    total = len(elements)
    rows: list[TagCoverage] = []
    for tag in tags:
        validator = validators.get(tag, _is_nonempty)
        present = missing = malformed = 0
        examples: list[str] = []
        for element_id, attrs in elements:
            if tag not in attrs:
                missing += 1
                if len(examples) < _MAX_EXAMPLES:
                    examples.append(element_id)
                continue
            present += 1
            if not validator(attrs[tag]):
                malformed += 1
                if len(examples) < _MAX_EXAMPLES:
                    examples.append(element_id)
        rows.append(
            TagCoverage(
                tag=tag,
                scope=scope,
                total=total,
                present=present,
                missing=missing,
                malformed=malformed,
                example_ids=tuple(sorted(examples)),
            )
        )
    return tuple(rows)


def audit_elements(
    elements: Sequence[tuple[str, Mapping[str, Any]]],
    *,
    scope: str,
    tags: Sequence[str] = DEFAULT_AUDIT_TAGS,
    validators: Mapping[str, Callable[[Any], bool]] | None = None,
) -> tuple[TagCoverage, ...]:
    """Audit (element_id, attributes) pairs for one scope ('node' or 'edge').

    Element ids are strings used only for deterministic gap examples.
    """
    if scope not in ("node", "edge"):
        raise AuditError(f"scope must be 'node' or 'edge'; got {scope!r}")
    return _coverage(elements, scope=scope, tags=tags, validators=validators or TAG_VALIDATORS)


def audit_graph(
    graph: Any,
    *,
    tags: Sequence[str] = DEFAULT_AUDIT_TAGS,
) -> AuditReport:
    """Audit a NetworkX graph (nodes + directed edges) without mutating it.

    Edge example ids use the deterministic form ``<u>-><v>``. For a
    MultiDiGraph every parallel edge is counted separately.
    """
    nodes = [(str(node_id), dict(data)) for node_id, data in graph.nodes(data=True)]
    edges = [
        (f"{u}->{v}", dict(data)) for u, v, data in graph.edges(data=True)
    ]
    return AuditReport(
        node_count=len(nodes),
        edge_count=len(edges),
        node_coverage=_coverage(nodes, scope="node", tags=tags, validators=TAG_VALIDATORS),
        edge_coverage=_coverage(edges, scope="edge", tags=tags, validators=TAG_VALIDATORS),
        tags=tuple(tags),
    )


def gap_register_rows(report: AuditReport) -> list[dict[str, Any]]:
    """Return one row per (scope, tag) with missing > 0 or malformed > 0.

    Order is deterministic: node rows first, then edge rows, each in the
    audited tag order.
    """
    rows: list[dict[str, Any]] = []
    for coverage in (*report.node_coverage, *report.edge_coverage):
        if coverage.missing > 0 or coverage.malformed > 0:
            rows.append(
                {
                    "tag": coverage.tag,
                    "scope": coverage.scope,
                    "total": coverage.total,
                    "present": coverage.present,
                    "missing": coverage.missing,
                    "malformed": coverage.malformed,
                    "present_fraction": round(coverage.present_fraction, 6),
                    "missing_fraction": round(coverage.missing_fraction, 6),
                    "malformed_fraction": round(coverage.malformed_fraction, 6),
                    "example_ids": ";".join(coverage.example_ids),
                }
            )
    return rows


GAP_REGISTER_COLUMNS: tuple[str, ...] = (
    "tag",
    "scope",
    "total",
    "present",
    "missing",
    "malformed",
    "present_fraction",
    "missing_fraction",
    "malformed_fraction",
    "example_ids",
)


def write_gap_register(rows: Sequence[Mapping[str, Any]], path: str | Path) -> Path:
    """Write gap rows as CSV (UTF-8, '\\n' line endings) and return the path."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(GAP_REGISTER_COLUMNS), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in GAP_REGISTER_COLUMNS})
    return destination


__all__ = [
    "DEFAULT_AUDIT_TAGS",
    "GAP_REGISTER_COLUMNS",
    "TAG_VALIDATORS",
    "AuditError",
    "AuditReport",
    "TagCoverage",
    "audit_elements",
    "audit_graph",
    "gap_register_rows",
    "write_gap_register",
]
