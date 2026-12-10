"""Stable, auditable identifiers linking OSM, SUMO and Unity.

ID format: ``f8:<kind>:<source>:<native>``

* kind: edge | junction | lane | tls | vehicle | detector
* source: osm | sumo | unity
* native: the native identifier (OSM way id, SUMO edge id, Unity object key)

Examples::

    f8:edge:osm:123456:fwd
    f8:junction:osm:987
    f8:tls:sumo:J42
    f8:edge:sumo:-123456:0        # lane 0 of reversed edge

The idmap (``idmap.csv`` per network) links each converted edge to its OSM
way, its SUMO edge id, and an optional Unity object key. SUMO edge ids stay
unique per directed edge: parallel OSM ways stay distinct, and reversed
directions carry a leading ``-`` plus a lane suffix for lane-level ids.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from typing import Any, Iterator, Mapping, Sequence

_VALID_KINDS = ("edge", "junction", "lane", "tls", "vehicle", "detector")
_VALID_SOURCES = ("osm", "sumo", "unity")
_PREFIX = "f8"


class StableIdError(ValueError):
    """Raised when a stable id or idmap row is malformed."""


@dataclass(frozen=True)
class StableId:
    """A parsed ``f8:<kind>:<source>:<native>`` identifier."""

    kind: str
    source: str
    native: str

    def __post_init__(self) -> None:
        if self.kind not in _VALID_KINDS:
            raise StableIdError(f"unknown kind: {self.kind!r} (valid: {_VALID_KINDS})")
        if self.source not in _VALID_SOURCES:
            raise StableIdError(
                f"unknown source: {self.source!r} (valid: {_VALID_SOURCES})"
            )
        if not isinstance(self.native, str) or not self.native.strip():
            raise StableIdError("native must be a non-empty string")

    def to_string(self) -> str:
        return f"{_PREFIX}:{self.kind}:{self.source}:{self.native}"

    @classmethod
    def from_string(cls, value: str) -> "StableId":
        if not isinstance(value, str) or not value.startswith(f"{_PREFIX}:"):
            raise StableIdError(
                f"stable id must start with '{_PREFIX}:'; got {value!r}"
            )
        parts = value.split(":", 3)
        if len(parts) != 4:
            raise StableIdError(
                f"stable id must have exactly 4 colon-separated fields: {value!r}"
            )
        _, kind, source, native = parts
        return cls(kind=kind, source=source, native=native)

    def __str__(self) -> str:
        return self.to_string()


@dataclass(frozen=True)
class IdMapRow:
    """One row of a per-network idmap."""

    f8_id: str
    osm_id: str
    osm_kind: str
    sumo_id: str | None = None
    unity_key: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.f8_id, str) or not self.f8_id.strip():
            raise StableIdError("f8_id must be a non-empty string")
        if not isinstance(self.osm_id, str) or not self.osm_id.strip():
            raise StableIdError("osm_id must be a non-empty string")
        if self.osm_kind not in ("node", "way", "relation"):
            raise StableIdError(
                f"osm_kind must be node/way/relation; got {self.osm_kind!r}"
            )
        try:
            StableId.from_string(self.f8_id)
        except StableIdError as exc:
            raise StableIdError(f"invalid f8_id {self.f8_id!r}: {exc}") from exc


@dataclass
class IdMap:
    """A per-network idmap linking OSM -> SUMO -> Unity identifiers.

    The map is built from converted SUMO edges so that every converted edge has
    exactly one row and every SUMO edge id is unique (bijective where required).
    """

    rows: list[IdMapRow] = field(default_factory=list)

    def add(
        self,
        *,
        osm_id: str,
        osm_kind: str,
        sumo_id: str | None = None,
        unity_key: str | None = None,
    ) -> IdMapRow:
        f8_source = "sumo" if sumo_id is not None else "osm"
        f8_kind = "lane" if (sumo_id is not None and ":" in sumo_id) else "edge"
        f8_id = StableId(kind=f8_kind, source=f8_source, native=osm_id).to_string()
        row = IdMapRow(
            f8_id=f8_id,
            osm_id=osm_id,
            osm_kind=osm_kind,
            sumo_id=sumo_id,
            unity_key=unity_key,
        )
        self.rows.append(row)
        return row

    def lookup_by_sumo(self, sumo_id: str) -> IdMapRow | None:
        for row in self.rows:
            if row.sumo_id == sumo_id:
                return row
        return None

    def lookup_by_unity(self, unity_key: str) -> IdMapRow | None:
        for row in self.rows:
            if row.unity_key == unity_key:
                return row
        return None

    def __iter__(self) -> Iterator[IdMapRow]:
        return iter(self.rows)

    def __len__(self) -> int:
        return len(self.rows)

    def to_csv(self) -> str:
        lines = ["f8_id,osm_id,osm_kind,sumo_id,unity_key"]
        for row in self.rows:
            lines.append(
                ",".join(
                    str(getattr(row, name)) if getattr(row, name) is not None else ""
                    for name in (
                        "f8_id",
                        "osm_id",
                        "osm_kind",
                        "sumo_id",
                        "unity_key",
                    )
                )
            )
        return "\n".join(lines) + "\n"

    @classmethod
    def from_csv(cls, text: str) -> "IdMap":
        reader = csv.DictReader(text.splitlines())
        required = {"f8_id", "osm_id", "osm_kind", "sumo_id", "unity_key"}
        if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
            raise StableIdError(
                f"idmap CSV must have columns {sorted(required)}; got {reader.fieldnames!r}"
            )
        idmap = cls()
        for record in reader:
            sumo_id = record.get("sumo_id") or None
            unity_key = record.get("unity_key") or None
            idmap.add(
                osm_id=record["osm_id"],
                osm_kind=record["osm_kind"],
                sumo_id=sumo_id,
                unity_key=unity_key,
            )
        return idmap

    def write_csv(self, path: str) -> None:
        from pathlib import Path

        output = Path(path)
        if output.exists():
            raise StableIdError(f"refusing to overwrite existing idmap: {output}")
        output.write_text(self.to_csv(), encoding="utf-8")

    @classmethod
    def read_csv(cls, path: str) -> "IdMap":
        from pathlib import Path

        return cls.from_csv(Path(path).read_text(encoding="utf-8"))

    def validate_bijective_on_sumo(self) -> None:
        """Assert each SUMO edge id maps to at most one row (bijective)."""
        seen: dict[str, IdMapRow] = {}
        for row in self.rows:
            if row.sumo_id is None:
                continue
            if row.sumo_id in seen:
                raise StableIdError(
                    f"sumo id {row.sumo_id!r} is not bijective: "
                    f"rows {seen[row.sumo_id].f8_id!r} and {row.f8_id!r}"
                )
            seen[row.sumo_id] = row

    def validate_every_edge_covered(self, sumo_edge_ids: Sequence[str]) -> None:
        """Assert every converted edge id has an idmap row."""
        missing = [edge_id for edge_id in sumo_edge_ids if self.lookup_by_sumo(edge_id) is None]
        if missing:
            raise StableIdError(
                f"{len(missing)} converted edge(s) missing from idmap: {missing[:5]}"
            )


_EDGE_DIRECTIONS = ("fwd", "rev")


def edge_native_id(osm_way_id: str | int, direction: str, segment_index: int) -> str:
    """Build the native part of a directed edge-segment stable id (ADR 2026-12-10).

    Format: ``<osm_way_id>:<fwd|rev>:<segment_index>`` where segment_index is
    the 0-based index along the simplified way geometry. Deterministic and
    unique per (way, direction, segment); the way id must not contain ':'
    so the native part always parses unambiguously.
    """
    way = str(osm_way_id).strip()
    if not way or ":" in way:
        raise StableIdError(f"osm way id must be non-empty without ':': {osm_way_id!r}")
    if direction not in _EDGE_DIRECTIONS:
        raise StableIdError(f"direction must be one of {_EDGE_DIRECTIONS}; got {direction!r}")
    if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 0:
        raise StableIdError(f"segment_index must be a non-negative int; got {segment_index!r}")
    return f"{way}:{direction}:{segment_index}"


def parse_edge_native_id(native: str) -> tuple[str, str, int]:
    """Parse an edge native id back into (osm_way_id, direction, segment_index)."""
    parts = native.split(":")
    if len(parts) != 3:
        raise StableIdError(f"edge native id must have 3 fields <way>:<direction>:<segment>; got {native!r}")
    way, direction, segment_text = parts
    if direction not in _EDGE_DIRECTIONS:
        raise StableIdError(f"direction must be one of {_EDGE_DIRECTIONS}; got {direction!r}")
    try:
        segment_index = int(segment_text)
    except ValueError as exc:
        raise StableIdError(f"segment_index must be an integer; got {segment_text!r}") from exc
    # Re-validate through the builder so parse is the exact inverse of build.
    if edge_native_id(way, direction, segment_index) != native:
        raise StableIdError(f"edge native id is not canonical: {native!r}")
    return way, direction, segment_index


def make_edge_stable_id(
    osm_way_id: str | int,
    direction: str,
    segment_index: int,
    *,
    source: str = "osm",
) -> StableId:
    """Build a full ``f8:edge:<source>:<way>:<direction>:<segment>`` stable id."""
    return StableId(
        kind="edge",
        source=source,
        native=edge_native_id(osm_way_id, direction, segment_index),
    )


__all__ = [
    "IdMap",
    "IdMapRow",
    "StableId",
    "StableIdError",
    "_PREFIX",
    "_VALID_KINDS",
    "_VALID_SOURCES",
    "edge_native_id",
    "make_edge_stable_id",
    "parse_edge_native_id",
]
