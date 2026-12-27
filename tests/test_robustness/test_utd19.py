"""Test detector matching and chronological holdout without raw ETH data."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import audit_utd19 as u


def test_utd19(tmp_path):
    db = pytest.importorskip("duckdb")
    (tmp_path / "detectors_public.csv").write_text(
        "citycode,detid\nx,1\ny,1\nx,2\nx,2\n"
    )
    records = ["day,interval,detid,flow,occ,error,city,speed"]
    for day in range(1, 6):
        for sec in range(0, 2700, 300):
            value = (100 if sec < 900 else 200) + (20 if day == 5 else 0)
            flag = "0" if sec == 2100 and day == 5 else ""
            records.append(f"2020-01-0{day},{sec},1,{value},0,{flag},x,")
    records.extend(["2020-01-05,0,2,10,0,,x,", "2020-01-05,0,3,10,0,,x,"])
    (tmp_path / "utd19_u.csv").write_text("\n".join(records) + "\n")
    with db.connect() as con:
        u.load(con, tmp_path)
        (row,) = u.analyse(con)
        (other,) = u.analyse(con, allow_zero=True)
        assert other["windows"] == 2
    assert row["windows"] == row["unmatched_metadata"] == row["ambiguous_metadata"] == 1
    assert (
        row["historical_mae"] == 20
        and row["persistence_mae"] == 100
        and row["adjusted_mae"] == 0
    )
    with pytest.raises(ValueError, match="size"):
        u.verify(tmp_path)
