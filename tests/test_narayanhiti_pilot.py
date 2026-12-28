"""Synthetic fixtures never leave pytest's temporary directory."""

import csv
import json
from pathlib import Path

import pytest


def rows(path):
    with path.open(newline="") as f:
        return list(csv.reader(f))


def save(path, data):
    with path.open("w", newline="") as f:
        csv.writer(f).writerows(data)


@pytest.fixture
def pilot(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import narayanhiti_pilot as p

    root = tmp_path / "pilot"
    p.create(root, "2027-01-12")
    return p, root


@pytest.fixture
def complete(pilot):
    p, root = pilot
    for period, tag in zip(p.PLAN, ("am", "pm"), strict=True):
        folder = root / period
        path = folder / "notes.json"
        meta = json.loads(path.read_text())
        meta.update(signal_cycling=True, police_override=False, notes="fixture")
        for c in meta["cycles"]:
            c.update(length_s=90, green_s={"E": 50, "S": 30, "W": 50})
        path.write_text(json.dumps(meta))
        path = folder / "signal_observations.csv"
        data = rows(path)
        for i in range(1, 6):
            for label, g in (("E+W", 50), ("S", 30)):
                data.append(
                    [
                        meta["date"],
                        p.SITE,
                        tag,
                        "D",
                        meta["start"],
                        "cycling",
                        "no",
                        i,
                        label,
                        g,
                        3,
                        2,
                        90,
                        "",
                        "",
                        "",
                    ]
                )
        save(path, data)
        for name in ("counts", "recount"):
            path = folder / (name + ".csv")
            data = rows(path)
            for r in data[1:]:
                leg, move, cls = r[2:5]
                n = 10 if leg != "W" and move == "left" and cls == "bus" else 0
                if tag == "pm" and leg == "E" and move == "through" and cls == "bus":
                    n = 10
                r[-2:] = [n, leg if name == "counts" else "Q"]
            save(path, data)
        path = folder / "coverage.csv"
        data = rows(path)
        for r in data[1:]:
            r[1:] = ["full"] * 3 + ["normal"]
        save(path, data)
    return p, root


def test_blank_is_not_zero(pilot):
    p, root = pilot
    report = p.review(root)
    assert "am_pm_turn_total_variation" not in report
    assert len(report["sha256"]) == 10
    for s in report["sessions"].values():
        assert s["filled"] == 0 and s["repeat"] is None and "turns" not in s
    with pytest.raises(FileExistsError):
        p.create(root, "2027-01-12")


def test_paired_distribution(complete):
    p, root = complete
    report = p.review(root)
    assert report["am_pm_turn_total_variation"] == {"E": 0.5, "S": 0, "W": None}
    s = report["sessions"]["morning"]
    assert not (s["timing_flags"] or s["count_issues"])
    assert s["review_flags"][0].startswith("W no crossings")
    assert s["filled"] == 432 and s["vehicle_classes"]["bus"] == 120
    assert s["repeat"]["primary"] == 10


@pytest.mark.parametrize(
    "filename,index,value,blocked",
    [
        ("recount", 7, "s", True),
        ("recount", 6, "1", True),
        ("coverage", 2, "partial", True),
        ("counts", 6, "", True),
        ("counts", 7, "S", True),
        ("signal_observations", 12, "80", False),
        ("signal_observations", 9, "45", False),
        ("signal_observations", 6, "sometimes", False),
    ],
)
def test_flags(complete, filename, index, value, blocked):
    p, root = complete
    path = root / "evening" / (filename + ".csv")
    data = rows(path)
    data[1][index] = value
    save(path, data)
    report = p.review(root)
    s = report["sessions"]["evening"]
    assert bool(s["count_issues"]) == blocked
    assert bool(s["timing_flags"]) != blocked
    assert ("am_pm_turn_total_variation" in report) != blocked


@pytest.mark.parametrize("n,blocked", [(9, False), (11, False), (12, True), (0, True)])
def test_repeat_relative_to_second(complete, n, blocked):
    p, root = complete
    path = root / "morning" / "counts.csv"
    data = rows(path)
    r = next(r for r in data if r[2:6] == ["E", "left", "bus", "09:30"])
    r[6] = n
    save(path, data)
    s = p.review(root)["sessions"]["morning"]
    assert bool(s["count_issues"]) == blocked
    assert s["repeat"]["absolute_difference"] == abs(n - 10)


def test_impossible_turn(complete):
    p, root = complete
    path = root / "evening" / "counts.csv"
    data = rows(path)
    next(r for r in data if r[2:4] == ["E", "right"])[6] = "1"
    save(path, data)
    assert "geometry" in p.review(root)["sessions"]["evening"]["count_issues"][0]


def test_override_preserves_descriptive_counts(complete):
    p, root = complete
    path = root / "morning" / "notes.json"
    data = json.loads(path.read_text())
    data["police_override"] = True
    path.write_text(json.dumps(data))
    s = p.review(root)["sessions"]["morning"]
    assert "turns" in s and s["timing_flags"]


def test_duplicate(complete):
    p, root = complete
    path = root / "morning" / "recount.csv"
    data = rows(path)
    save(path, data + [data[1]])
    with pytest.raises(ValueError, match="duplicate"):
        p.review(root)
