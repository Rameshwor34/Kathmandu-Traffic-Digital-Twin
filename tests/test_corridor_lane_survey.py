"""Only test fixtures supply observations. The tracked survey stays blank."""

import csv
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "docs/corridor-lanes.csv"


@pytest.fixture
def survey(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import corridor_lane_survey
    return corridor_lane_survey


def read(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@pytest.fixture
def model(survey):
    return [{k: v for k, v in row.items() if k not in survey.FIELDS} for row in read(SHEET)]


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def test_blank_sheet_covers_measured_fallback_sites(survey, model, tmp_path):
    assert len(model) == 12
    assert not survey.check(SHEET, model)
    sites = {r["model_lane"]: r for r in model}
    events = read(ROOT / "research/results/movement/overload_events.csv")
    flagged = {r["lane"] for r in events if r["policy"] == "fallback" and r["measured"] == "1"}
    assert flagged == {"169442477_2", "171215516#0_1"}
    assert flagged <= sites.keys()
    assert sites["1053862210_0"]["model_length_m"] == "18.95"
    assert sites["1053862210_1"]["model_links"] == "u-turn>-1053862210_1"
    path = tmp_path / "survey.csv"
    survey.create(path, model)
    with pytest.raises(FileExistsError):
        survey.create(path, model)
    assert read(path) == read(SHEET)


@pytest.mark.requires_external_data
def test_model_rows_match_pinned_subnet(survey, model):
    if not survey.NET.is_file():
        pytest.skip("local corridor subnet absent")
    config = yaml.safe_load((ROOT / "configs/experiments/s8_sweep.yaml").read_text(encoding="utf-8"))
    assert survey.reference(survey.NET, config["tuning"]["subnet_sha256"]) == model


def test_network_hash_checked_before_parsing(survey, tmp_path):
    path = tmp_path / "wrong.net.xml"
    path.write_bytes(b"wrong network")
    with pytest.raises(ValueError, match="frozen S8"):
        survey.reference(path, "0" * 64)


def test_partial_visit_reports_only_supplied_evidence(survey, model, tmp_path):
    rows = read(SHEET)
    row = next(r for r in rows if r["model_lane"] == "1053862210_1")
    row.update(start_local="2026-01-02 08:30", observer="fixture", length_m="17.95",
               turns_seen="through", lane_change_blocked="yes")
    rows[0]["end_lon"] = rows[0]["end_lon"].rstrip("0")
    path = tmp_path / "survey.csv"
    write(path, rows[::-1])
    assert survey.check(path, model) == [
        "1053862210_1: length difference -1.00 m, extra turns through, lane change blocked yes"
    ]


@pytest.mark.parametrize("field,value", [
    ("model_length_m", "999"), ("model_links", "left"), ("model_lane", "unknown"),
    ("observer", ""), ("start_local", "2026-02-30 11:00"), ("length_m", "nan"),
    ("length_m", "-2"), ("turns_seen", "sideways"), ("lane_change_blocked", "maybe"),
])
def test_bad_field_rejected(survey, model, tmp_path, field, value):
    rows = read(SHEET)
    rows[0].update(start_local="2026-01-02 08:30", observer="fixture", notes="fixture")
    rows[0][field] = value
    path = tmp_path / "survey.csv"
    write(path, rows)
    with pytest.raises(ValueError):
        survey.check(path, model)


def test_missing_and_repeated_lanes_fail(survey, model, tmp_path):
    rows = read(SHEET)
    path = tmp_path / "survey.csv"
    for invalid in (rows[1:], rows + rows[:1]):
        write(path, invalid)
        with pytest.raises(ValueError):
            survey.check(path, model)
