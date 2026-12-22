"""Local fixtures only. Never write test counts under data/observed."""

import csv
import json
from pathlib import Path

import pytest


@pytest.fixture
def counts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import corridor_counts
    return corridor_counts


@pytest.fixture
def visit(counts, tmp_path):
    folder = tmp_path / "visit"
    counts.create(folder, "2026-12-22", "durbar_marg", "morning", "08:30", ["west", "east"])
    return folder


def complete(folder):
    path = folder / "notes.json"
    notes = json.loads(path.read_text())
    notes.update(signal_cycling=True, police_override=False)
    for cycle in notes["cycles"]:
        cycle.update(length_s=90, green_s={"west": 50, "east": 50})
    path.write_text(json.dumps(notes))
    with (folder / "counts.csv").open(newline="") as f:
        rows = list(csv.reader(f))
    for row in rows[1:]:
        row[-2:] = ["0", "fixture-observer"]
    rows[1][-2] = "7"
    rows[-1][-2] = "3"
    save(folder, rows)
    return rows


def save(folder, rows):
    with (folder / "counts.csv").open("w", newline="") as f:
        csv.writer(f).writerows(rows)


def test_blank_and_printable(counts, visit):
    report = counts.check(visit)
    assert report["filled"] == 0 and report["expected"] == 288
    assert "vehicles" not in report
    sheet = (visit / "tally.html").read_text()
    assert sheet.count("<section>") == 2
    assert sheet.count("<td></td>") == 288
    assert "09:45" in sheet and "10:00" not in sheet
    with pytest.raises(FileExistsError):
        counts.create(visit, "2026-12-22", "durbar_marg", "morning", "08:30", ["west"])


def test_complete_rollups_without_observer_ids(counts, visit):
    complete(visit)
    report = counts.check(visit)
    assert report["issues"] == []
    assert report["vehicles"] == 10
    assert list(report["vehicles_by_bin"].values()) == [7, 0, 0, 0, 0, 3]
    assert report["turns_by_approach"]["west"]["left"] == 7
    assert report["turns_by_approach"]["east"]["u-turn"] == 3
    assert report["vehicles_by_class"]["motorcycle"] == 7
    assert "fixture-observer" not in json.dumps(report)


def test_blank_is_not_zero(counts, visit):
    rows = complete(visit)
    rows[2][-2] = ""
    save(visit, rows)
    report = counts.check(visit)
    assert report["issues"] == ["1 blank counts"]
    assert "vehicles_by_bin" not in report


@pytest.mark.parametrize("key,value", [("police_override", True), ("signal_cycling", False),
                                       ("signal_cycling", None)])
def test_signal_conditions(counts, visit, key, value):
    complete(visit)
    path = visit / "notes.json"
    notes = json.loads(path.read_text())
    notes[key] = value
    path.write_text(json.dumps(notes))
    report = counts.check(visit)
    assert report["issues"] and "vehicles" not in report


@pytest.mark.parametrize("column,value", [(0, "2026-12-21"), (1, "unknown"), (2, "other"),
                                          (3, "invalid"), (4, "car"), (5, "10:00"),
                                          (6, "-1"), (6, "4.5"), (7, "")])
def test_invalid_cell(counts, visit, column, value):
    rows = complete(visit)
    rows[1][column] = value
    save(visit, rows)
    with pytest.raises(ValueError):
        counts.check(visit)


def test_required_rows(counts, visit):
    rows = complete(visit)
    for invalid in (rows[:-1], rows + rows[1:2]):
        save(visit, invalid)
        with pytest.raises(ValueError):
            counts.check(visit)


def test_cycles(counts, visit):
    complete(visit)
    path = visit / "notes.json"
    notes = json.loads(path.read_text())
    for value in (None, -1, 91, True, "50"):
        notes["cycles"][0]["green_s"]["east"] = value
        path.write_text(json.dumps(notes))
        if value is None:
            assert counts.check(visit)["issues"] == ["cycle 1 incomplete"]
        else:
            with pytest.raises(ValueError):
                counts.check(visit)


def test_windows(counts):
    assert counts.bins("evening", "16:30")[-1] == "17:45"
    assert counts.bins("offpeak", "10:00") == ["10:00", "10:15", "10:30", "10:45"]
    for start in ("07:45", "09:45", "10:01", "16:00", "23:15"):
        with pytest.raises(ValueError):
            counts.bins("offpeak", start)


@pytest.fixture
def visits(counts, tmp_path):
    folders = []
    for period, start in (("morning", "08:30"), ("offpeak", "11:00"), ("evening", "16:30")):
        folder = tmp_path / period
        counts.create(folder, "2026-12-22", "durbar_marg", period, start, ["west", "east"])
        complete(folder)
        folders.append(folder)
    return folders


def test_review_normalizes_periods_and_limits_coverage(counts, visits):
    report = counts.review(visits[::-1])
    assert report == counts.review(visits)
    assert report["surveyed_minutes"] == 240
    assert report["vehicles_in_surveyed_windows"] == 30
    assert report["sessions"]["offpeak"]["mean_vehicles_per_hour"] == 10
    peak = report["sessions"]["morning"]
    assert peak["mean_vehicles_per_hour"] == 6.67
    assert peak["busiest_hour_start"] == "08:30"
    assert peak["busiest_hour_vehicles"] == 7
    assert peak["mean_cycle_s"] == 90
    assert peak["mean_green_s"] == {"west": 50, "east": 50}


def test_review_sliding_hour_and_zero_tie(counts, visits):
    rows = complete(visits[0])
    for row in rows[1:]:
        row[6] = "0"
    save(visits[0], rows)
    morning = counts.review(visits)["sessions"]["morning"]
    assert morning["busiest_hour_vehicles"] == 0
    assert morning["busiest_hour_start"] == "08:30"
    for row in rows[1:]:
        if row[5] in {"08:45", "09:30"}:
            row[6] = "1"
    save(visits[0], rows)
    morning = counts.review(visits)["sessions"]["morning"]
    assert morning["busiest_hour_start"] == "08:45"
    assert morning["busiest_hour_vehicles"] == 96


def test_review_rejects_duplicate_or_missing_windows(counts, visits):
    with pytest.raises(ValueError, match="repeated"):
        counts.review([visits[0], visits[0], visits[2]])
    assert counts.review(visits[1:]) == {"issues": ["missing morning session"]}


@pytest.mark.parametrize("day,station,approaches", [
    ("2026-12-23", "durbar_marg", ["west", "east"]),
    ("2026-12-22", "313286659", ["west", "east"]),
    ("2026-12-22", "durbar_marg", ["west", "south"]),
])
def test_review_rejects_incompatible_sites(counts, visits, tmp_path, day, station, approaches):
    folder = tmp_path / "another"
    counts.create(folder, day, station, "morning", "08:30", approaches)
    with pytest.raises(ValueError, match="date, junction"):
        counts.review([folder, *visits[1:]])


def test_review_cli_private_and_no_overwrite(counts, visits, tmp_path, monkeypatch, capsys):
    import sys

    out = tmp_path / "summary.json"
    notes = visits[1] / "notes.json"
    data = json.loads(notes.read_text())
    data.update(notes="private field notes", police_override=True)
    notes.write_text(json.dumps(data))
    monkeypatch.setattr(sys, "argv", ["corridor_counts", "review", *map(str, visits),
                                     "--output", str(out)])
    assert counts.main() == 1
    assert not out.exists()
    assert set(json.loads(capsys.readouterr().out)) == {"issues"}
    data["police_override"] = False
    notes.write_text(json.dumps(data))
    assert counts.main() == 0
    text = out.read_text()
    assert "private field notes" not in text and "fixture-observer" not in text
    assert json.loads(text) == counts.review(visits)
    with pytest.raises(SystemExit) as error:
        counts.main()
    assert error.value.code == 2
    assert out.read_text() == text


def test_create_day_validates_before_writing(counts, tmp_path):
    folder = tmp_path / "visits"
    args = (folder, "2026-12-22", "durbar_marg")
    approaches = ["from_west", "from_east", "from_south"]
    with pytest.raises(ValueError, match="overlaps"):
        counts.create_day(*args, "09:00", approaches)
    assert not folder.exists()
    assert counts.create_day(*args, "11:00", approaches) == 1152
    with pytest.raises(FileExistsError):
        counts.create_day(*args, "11:00", approaches)
    for period in ("morning", "offpeak", "evening"):
        summary = counts.check(folder / period)
        assert summary["approaches"] == sorted(approaches)
        assert summary["filled"] == 0
        assert (folder / period / "tally.html").is_file()
    assert "sessions" not in counts.review(list(folder.iterdir()))
