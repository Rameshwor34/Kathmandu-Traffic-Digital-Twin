"""Rebuild follow-up findings and check observation gates without field inputs."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_follow as a
import field_follow as field
import probe_information as p


def test_follow():
    rows = a.read(a.OUT / "follow.csv")
    original = a.read(a.ROOT / "r2/runs_medium.csv")
    result = a.report(a.validate(rows, original))
    assert [{k: str(v) for k, v in r.items()} for r in result] == a.read(
        a.OUT / "follow_summary.csv"
    )
    for row in rows:
        if row["mode"] == "override":
            assert p.schedule(int(row["seed"])) == (
                int(row["begin_s"]),
                int(row["end_s"]),
            )
    changed = next(r for r in rows if r["mode"] == "motorcycle")
    changed["hidden_in_cohort"] = "0"
    with pytest.raises(ValueError, match="exposure"):
        a.validate(rows, original)


def test_measurement():
    base = [0] * 2400
    treated = [0] * 1500 + [200] * 120 + [0] * 780
    assert p.recovery_after(base, treated, 1500, 60) == 120
    assert p.recovery_after(base, [20] * 2400, 1800, 180) == "censored"
    assert a.capped("censored") == a.capped("600") == 420
    assert a.capped("0") == 0
    with pytest.raises(ValueError):
        p.recovery_after(base, treated, 2390, 60)
    x, y = p.MAIN_STATES
    metrics = p.service([x] * 60 + [y] * 1680 + [x] * 60)
    assert metrics == {
        "a_green_s": 120,
        "b_green_s": 1680,
        "a_gap_s": 1680,
        "b_gap_s": 60,
    }
    assert p.service([x] * 1800)["b_gap_s"] == 1800


def test_field(tmp_path):
    folder = tmp_path / "visits"
    field.create(folder)
    with pytest.raises(ValueError, match="missing"):
        field.review(folder)

    def write(name, body):
        (folder / (name + ".csv")).write_text(
            ",".join(field.HEADERS[name]) + "\n" + body
        )

    write(
        "visits",
        "1,2026-10-05,31151322,08:30,3600,2,A\n2,2026-10-06,313286659,16:30,3600,0,B\n",
    )
    with pytest.raises(ValueError, match="mismatch"):
        field.review(folder)
    write("events", "1,0,80,1,0,E\n1,200,300,0,0,S\n")
    write("detection", "1,900,E,motorcycle,100,70,4,102\n1,900,E,bus,0,0,1,0\n")
    data = field.review(folder)
    assert data["visits"]["1"]["complete_lengths"] == [100]
    assert data["visits"]["1"]["observed_starts"] == 1
    assert data["visits"]["2"]["episodes"] == 0
    assert data["detection"]["bus"]["miss_rate"] is None
    assert data["detection"]["motorcycle"]["miss_rate"] == pytest.approx(0.3)
    write("detection", "1,900,E,motorcycle,100,99,4,75\n")
    with pytest.raises(ValueError, match="reconcile"):
        field.review(folder)
    write("detection", "")
    write("events", "1,0,301,1,0,E\n1,200,300,0,0,S\n")
    with pytest.raises(ValueError, match="overlap"):
        field.review(folder)
