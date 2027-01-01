"""Integrity of the moving-camera measurements and their time units."""
import math
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core120_ride_report as ride


def test_existing_ride_table():
    rows = ride.series(ride.OUTPUT)
    for key in ["before-times", "interim-times", "reduced-times", "ride-1", "ride-2", "ride-3"]:
        assert len(ride.validate(rows, key)) == 360


@pytest.mark.parametrize("bad", [math.inf, -1, 0, math.nan])
def test_reject_invalid_frame_intervals(bad):
    rows = [dict(frame=i, ms=16) for i in range(360)]
    rows[15]["ms"] = bad
    with pytest.raises(ValueError, match="frame time"):
        ride.validate(rows, "ms")


@pytest.mark.parametrize("file,columns,count", [
    ("ride_uhd.csv", ["uhd-original", "uhd-enhanced"], 1800),
    ("ride_endurance.csv", ["endurance-times"], 5400),
])
def test_uhd_capture_lengths(file, columns, count):
    rows = ride.series(ride.OUTPUT.with_name(file))
    for key in columns:
        assert len(ride.validate(rows, key, count)) == count
        with pytest.raises(ValueError, match="ordered"):
            ride.validate(rows, key)


def test_reject_repeated_frame():
    rows = [dict(frame=i, ms=16) for i in range(360)]
    rows[-1] = rows[0]
    with pytest.raises(ValueError, match="ordered"):
        ride.validate(rows, "ms")
