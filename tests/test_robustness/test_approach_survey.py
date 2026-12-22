"""The approach sheet must match the published network, and a filled sheet must rebuild it."""
import csv
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "docs/corridor-approaches.csv"


@pytest.fixture(scope="module")
def survey():
    pytest.importorskip("libsumo")
    sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "src")]
    import approach_survey
    if not approach_survey.copies.NET.is_file():
        pytest.skip("corridor subnet is not built")
    return approach_survey


@pytest.fixture(scope="module")
def root(survey):
    return ET.parse(survey.copies.NET).getroot()


def filled(target, values):
    """Copy of the blank sheet with invented test values. Never survey data."""
    with SHEET.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        row.update(values.get(row["road"], {}))
    with target.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return target


def test_blank_sheet_matches_the_network_and_holds_no_observation(survey, root):
    rows = survey.reference(root)
    with SHEET.open(encoding="utf-8", newline="") as stream:
        sheet = list(csv.DictReader(stream))
    assert [{k: r[k] for k in survey.MODEL} for r in sheet] == rows
    assert survey.surveyed(SHEET, rows) == {}


@pytest.mark.parametrize("values, message", [
    ({"queues_formed": "2"}, "start_local and observer"),
    ({"queues_formed": "12", "start_local": "2027-01-04 09:00", "observer": "T"}, "queues_formed"),
    ({"width_m": "nan", "start_local": "2027-01-04 09:00", "observer": "T"}, "width_m"),
    ({"start_local": "4 Jan", "observer": "T"}, "does not match format"),
])
def test_bad_rows_are_refused(survey, root, tmp_path, values, message):
    sheet = filled(tmp_path / "s.csv", {"169442477": values})
    with pytest.raises(ValueError, match=message):
        survey.surveyed(sheet, survey.reference(root))


def test_filled_sheet_rebuilds_only_the_observed_approaches(survey, root, tmp_path, monkeypatch):
    seen = {"start_local": "2027-01-04 09:00", "observer": "T"}
    sheet = filled(tmp_path / "s.csv", {
        "169442477": {**seen, "marked_lanes": "2", "queues_formed": "3", "width_m": "7.5"},
        "224839048#2": {**seen, "queues_formed": "2", "width_m": "7.0"},
        "-4840283#0": {**seen, "queues_formed": "1"}})  # no width, so not rebuilt
    target = tmp_path / "net/surveyed.net.xml"
    monkeypatch.setattr(sys, "argv", ["x", "--build", str(sheet), str(target)])
    before = survey.copies.NET.read_bytes()
    survey.main()
    assert survey.copies.NET.read_bytes() == before
    lanes = {e.get("id"): len(e.findall("lane")) for e in ET.parse(target).getroot().findall("edge")
             if e.get("function") != "internal"}
    old = {e.get("id"): len(e.findall("lane")) for e in root.findall("edge") if e.get("function") != "internal"}
    assert {k: v for k, v in lanes.items() if v != old[k]} == {"169442477": 3, "224839048#2": 2}
