import math
import sys
from pathlib import Path

import pytest

duckdb = pytest.importorskip("duckdb")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import forecast_errors as fe  # noqa: E402


def write(folder, factor):
    """12 detectors, 10 weekdays and a weekend, one clock hour. The last two weekdays are scaled."""
    lines = ["day,interval,detid,flow,occ,error,city,speed"]
    for d in range(2, 14):  # 2 January 2017 was a Monday
        for k in range(12):
            base = 200 + 50 * k
            scale = factor * (1.1 if k % 2 else 1 / 1.1) if d in (12, 13) else 5 if d in (7, 8) else 1
            for s in range(12):
                lines.append(f"2017-01-{d:02d},{8 * 3600 + 300 * s},x{k},{base * scale},0,,t,")
    lines.append(f"2017-01-13,{9 * 3600},x0,500,0,,t,")  # one reading is no full hour
    (folder / "utd19_u.csv").write_text("\n".join(lines) + "\n")


def test_known_error_is_recovered(tmp_path):
    write(tmp_path, 1.3)
    with duckdb.connect() as con:
        fe.hourly(con, tmp_path)
        fe.ratios(con)
        rows = fe.summary(con)
    assert [r["source"] for r in rows] == ["count", "profile"]
    for r in rows:
        assert (r["windows"], r["detectors"], r["test_days"], r["city_hours"]) == (24, 12, 2, 2)
        assert r["common_mean"] == pytest.approx(math.log(1.3), abs=0.02)
        assert r["common_sd"] == pytest.approx(0, abs=1e-9)
        assert r["own_sd"] == pytest.approx(math.log(1.1), abs=1e-3)
        assert r["e_mean"] == pytest.approx(math.log(1.3), abs=1e-4)
    assert fe.pooled(rows, "count")["cities"] == 1


def test_flagged_hours_are_dropped(tmp_path):
    write(tmp_path, 1.0)
    path = tmp_path / "utd19_u.csv"
    path.write_text(path.read_text().replace(",0,,t,", ",0,1,t,", 1))
    with duckdb.connect() as con:
        fe.hourly(con, tmp_path)
        assert con.execute("SELECT count(*) FROM hours").fetchone()[0] == 119
