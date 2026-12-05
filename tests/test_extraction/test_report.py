"""Tests for auditable extraction diagnostics reports."""

from __future__ import annotations

import json

import pytest

from traffic_twin.extraction.report import (
    REPORT_SCHEMA_VERSION,
    STANDING_LIMITATIONS,
    ReportError,
    build_extraction_report,
    render_markdown,
    to_json,
    write_report,
)


def _report(**overrides) -> dict:
    values = dict(
        run_id="run01",
        created_utc="2026-12-05T10:00:00.000000Z",
        scope="Kathmandu Metropolitan City",
        sources={"pbf": {"size_bytes": 415262907, "checksum_status": "verified"}},
        boundary={"area_km2_epsg32645": 49.474625},
        configuration={"policy_id": "kathmandu_mixed_motor_vehicle_v1"},
        parameters={"max_extraction_seconds": 900},
        geometry={"incomplete_way_count": 0},
        policy={"included_way_count": 10},
        graph={"node_count": 5, "directed_edge_count": 6},
    )
    values.update(overrides)
    return build_extraction_report(**values)


def test_report_records_its_schema_version() -> None:
    assert _report()["report_schema_version"] == REPORT_SCHEMA_VERSION


def test_report_states_that_the_scope_is_not_the_full_valley() -> None:
    assert _report()["run"]["scope_is_full_valley"] is False


def test_report_always_carries_the_standing_limitations() -> None:
    assert _report()["limitations"] == list(STANDING_LIMITATIONS)
    assert any("not a traffic simulation" in item for item in STANDING_LIMITATIONS)


def test_report_sections_are_sorted_for_determinism() -> None:
    report = _report(sources={"z": {"a": 1}, "a": {"b": 2}})
    assert list(report["sources"]) == ["a", "z"]


def test_missing_optional_sections_are_labelled_not_invented() -> None:
    report = _report()
    assert report["graph"]["node_count"] == 5
    assert report["publication"] == {"status": "not_recorded"}
    assert report["artifacts"] == {}


def test_unavailable_graph_is_reported_as_null() -> None:
    assert _report(graph=None)["graph"] is None


def test_run_id_is_required() -> None:
    with pytest.raises(ReportError, match="run_id"):
        _report(run_id="")


def test_scope_is_required() -> None:
    with pytest.raises(ReportError, match="scope"):
        _report(scope="  ")


def test_sections_must_be_mappings() -> None:
    with pytest.raises(ReportError, match="boundary must be a mapping"):
        _report(boundary=["not", "a", "mapping"])


def test_json_output_is_stable() -> None:
    assert to_json(_report()) == to_json(_report())
    assert to_json(_report()).endswith("\n")
    assert json.loads(to_json(_report()))["run"]["run_id"] == "run01"


def test_wrong_schema_version_is_refused() -> None:
    report = _report()
    report["report_schema_version"] = 2
    with pytest.raises(ReportError, match="report_schema_version must be 1"):
        to_json(report)


def test_markdown_restates_the_limitations() -> None:
    markdown = render_markdown(_report())
    assert "# OSM extraction diagnostics" in markdown
    assert "## Limitations" in markdown
    assert "not a traffic simulation" in markdown
    assert "Full Kathmandu Valley: no" in markdown


def test_markdown_does_not_invent_values_for_empty_sections() -> None:
    markdown = render_markdown(_report(artifacts={}))
    assert "_No values recorded._" in markdown


def test_write_report_produces_both_files(tmp_path) -> None:
    json_path, markdown_path = write_report(_report(), tmp_path)
    assert json_path.name == "extraction-report.json"
    assert markdown_path.name == "extraction-report.md"
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["run"]["run_id"] == "run01"
    assert markdown_path.read_text(encoding="utf-8").startswith(
        "# OSM extraction diagnostics"
    )


def test_write_report_refuses_to_overwrite_by_default(tmp_path) -> None:
    write_report(_report(), tmp_path)
    with pytest.raises(ReportError, match="refusing to overwrite"):
        write_report(_report(run_id="run02"), tmp_path)


def test_write_report_can_overwrite_when_asked(tmp_path) -> None:
    write_report(_report(), tmp_path)
    json_path, _ = write_report(_report(run_id="run02"), tmp_path, overwrite=True)
    assert json.loads(json_path.read_text(encoding="utf-8"))["run"]["run_id"] == "run02"


def test_write_report_leaves_no_temporary_files(tmp_path) -> None:
    write_report(_report(), tmp_path)
    assert sorted(item.name for item in tmp_path.iterdir()) == [
        "extraction-report.json",
        "extraction-report.md",
    ]


def test_custom_stem_is_respected(tmp_path) -> None:
    json_path, _ = write_report(_report(), tmp_path, stem="diagnostics")
    assert json_path.name == "diagnostics.json"
