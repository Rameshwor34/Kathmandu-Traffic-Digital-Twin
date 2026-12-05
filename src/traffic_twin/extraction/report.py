"""Auditable extraction diagnostics: stable JSON plus an optional Markdown view.

The report is deliberately a *description of what happened*, not a summary of
what the run hoped to achieve. Every section states either a measured value or
explicitly says the value is unavailable. Sections that could be mistaken for
traffic observations carry their limitations next to the numbers.

Writes are atomic and refuse to overwrite an existing report unless asked, so a
diagnostics file can never be silently replaced by a later, different run.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping

REPORT_SCHEMA_VERSION = 1

#: Capabilities this pipeline does not provide, stated in every report.
STANDING_LIMITATIONS = (
    "The road graph is an OpenStreetMap-derived network representation, not a traffic simulation.",
    "No traffic counts, calibrated demand, or validated travel times are produced by extraction.",
    "OSM traffic-control tagging is community-maintained; signal inventory completeness is unknown.",
    "Access annotations record source tags only; no conditional expression is evaluated and no routing verdict is given.",
    "Synthetic fixtures used in tests are never presented as Kathmandu measurements.",
)


class ReportError(ValueError):
    """Raised when a diagnostics report cannot be assembled or written."""


def build_extraction_report(
    *,
    run_id: str,
    created_utc: str,
    scope: str,
    sources: Mapping[str, Any],
    boundary: Mapping[str, Any],
    configuration: Mapping[str, Any],
    parameters: Mapping[str, Any],
    geometry: Mapping[str, Any],
    policy: Mapping[str, Any],
    graph: Mapping[str, Any] | None,
    artifacts: Mapping[str, Any] | None = None,
    publication: Mapping[str, Any] | None = None,
    runtime: Mapping[str, Any] | None = None,
    limitations: tuple[str, ...] = STANDING_LIMITATIONS,
) -> dict[str, Any]:
    """Assemble a deterministic, JSON-serializable diagnostics document."""
    if not isinstance(run_id, str) or not run_id:
        raise ReportError("run_id must be a non-empty string")
    if not isinstance(scope, str) or not scope.strip():
        raise ReportError("scope must be a non-empty string")
    for label, value in (
        ("sources", sources),
        ("boundary", boundary),
        ("configuration", configuration),
        ("parameters", parameters),
        ("geometry", geometry),
        ("policy", policy),
    ):
        if not isinstance(value, Mapping):
            raise ReportError(f"{label} must be a mapping")

    return {
        "report_schema_version": REPORT_SCHEMA_VERSION,
        "run": {
            "run_id": run_id,
            "created_utc": created_utc,
            "scope": scope,
            "scope_is_full_valley": False,
        },
        "sources": _plain(sources),
        "boundary": _plain(boundary),
        "configuration": _plain(configuration),
        "parameters": _plain(parameters),
        "geometry": _plain(geometry),
        "policy": _plain(policy),
        "graph": None if graph is None else _plain(graph),
        "artifacts": _plain(artifacts or {}),
        "publication": _plain(publication or {"status": "not_recorded"}),
        "runtime": _plain(runtime or {}),
        "limitations": list(limitations),
    }


def _plain(value: Any) -> Any:
    """Convert mappings and sequences to plain JSON-ready values, sorted."""
    if isinstance(value, Mapping):
        return {str(key): _plain(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, Path):
        return value.as_posix()
    return value


def to_json(report: Mapping[str, Any]) -> str:
    """Stable JSON text: sorted keys, fixed indentation, trailing newline."""
    _require_report(report)
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def _require_report(report: Mapping[str, Any]) -> None:
    if not isinstance(report, Mapping):
        raise ReportError("report must be a mapping")
    version = report.get("report_schema_version")
    if version != REPORT_SCHEMA_VERSION:
        raise ReportError(
            f"report_schema_version must be {REPORT_SCHEMA_VERSION}, got {version!r}"
        )


def render_markdown(report: Mapping[str, Any]) -> str:
    """Render a human-readable view that does not add any new claim."""
    _require_report(report)
    run = report.get("run", {})
    lines = [
        "# OSM extraction diagnostics",
        "",
        f"- Run ID: `{run.get('run_id')}`",
        f"- Created (UTC): `{run.get('created_utc')}`",
        f"- Scope: {run.get('scope')}",
        f"- Full Kathmandu Valley: {'yes' if run.get('scope_is_full_valley') else 'no'}",
        "",
    ]

    for section in (
        "sources",
        "boundary",
        "configuration",
        "parameters",
        "geometry",
        "policy",
        "graph",
        "artifacts",
        "publication",
        "runtime",
    ):
        payload = report.get(section)
        lines.append(f"## {section.title()}")
        lines.append("")
        if payload in (None, {}, []):
            lines.append("_No values recorded._")
        else:
            lines.extend(_flatten_markdown(payload))
        lines.append("")

    lines.append("## Limitations")
    lines.append("")
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    lines.append("")
    return "\n".join(lines)


def _flatten_markdown(payload: Any, prefix: str = "") -> list[str]:
    lines: list[str] = []
    if isinstance(payload, Mapping):
        for key in sorted(payload, key=str):
            value = payload[key]
            label = f"{prefix}{key}"
            if isinstance(value, (Mapping, list, tuple)):
                lines.extend(_flatten_markdown(value, prefix=f"{label}."))
            else:
                lines.append(f"- `{label}`: {_format_scalar(value)}")
        return lines
    if isinstance(payload, (list, tuple)):
        for index, value in enumerate(payload):
            label = f"{prefix}{index}"
            if isinstance(value, (Mapping, list, tuple)):
                lines.extend(_flatten_markdown(value, prefix=f"{label}."))
            else:
                lines.append(f"- `{label}`: {_format_scalar(value)}")
        return lines
    lines.append(f"- {_format_scalar(payload)}")
    return lines


def _format_scalar(value: Any) -> str:
    if value is None:
        return "not available"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def write_report(
    report: Mapping[str, Any],
    directory: str | Path,
    *,
    stem: str = "extraction-report",
    overwrite: bool = False,
) -> tuple[Path, Path]:
    """Write JSON and Markdown reports atomically; return their paths.

    Raises:
        ReportError: the destination already holds a report and ``overwrite``
            is not set.
    """
    target_dir = Path(directory)
    target_dir.mkdir(parents=True, exist_ok=True)
    json_path = target_dir / f"{stem}.json"
    markdown_path = target_dir / f"{stem}.md"
    if not overwrite:
        for path in (json_path, markdown_path):
            if path.exists():
                raise ReportError(
                    f"refusing to overwrite an existing report: {path}"
                )

    _atomic_write(json_path, to_json(report))
    _atomic_write(markdown_path, render_markdown(report))
    return json_path, markdown_path


def _atomic_write(destination: Path, content: str) -> None:
    handle, temporary = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=str(destination.parent)
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


__all__ = [
    "REPORT_SCHEMA_VERSION",
    "STANDING_LIMITATIONS",
    "ReportError",
    "build_extraction_report",
    "render_markdown",
    "to_json",
    "write_report",
]
