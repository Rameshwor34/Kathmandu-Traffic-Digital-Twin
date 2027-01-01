import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_margin as study  # noqa: E402


def rows(shift):
    out = []
    for c, level in enumerate((1500, 2000)):
        for d in range(8):
            for r in range(2):
                for arm in ("a", "b"):
                    delay = 50 + 10 * c + d + r + (shift if arm == "a" else 0)
                    out.append(dict(pattern="p", level_veh_h=str(level), draw=str(d), replicate=str(r),
                                    arm=arm, cohort="100", finished="98", unfinished="1",
                                    never_inserted="1", mean_delay_s=str(delay),
                                    routes_sha256=f"{c}{d}{r}"))
    return out


def test_a_constant_gain_is_found_exactly():
    _, delay, left, size = study.panel(rows(-4.0), ["a", "b"])
    got = study.compare(delay, left, size, ["a", "b"], "a", "b")
    assert got["mean_s"] == -4 and got["ci95_s"] == [-4, -4] and got["draws_first_lower"] == 16
    assert got["sign_flip_p"] < 0.001
    assert got["open_trip_range_300s"] == [-10.0, 2.0]  # 2 of 100 open trips, 300 s each


def test_no_difference_is_not_significant():
    _, delay, left, size = study.panel(rows(0.0), ["a", "b"])
    noise = np.random.default_rng(1).normal(0, 5, delay.shape[:3])
    delay[..., 0] += noise - noise.mean()
    assert study.compare(delay, left, size, ["a", "b"], "a", "b")["sign_flip_p"] > 0.5


def test_bad_tables_are_rejected():
    data = rows(0.0)
    with pytest.raises(ValueError, match="incomplete"):
        study.panel(data[:-1], ["a", "b"])
    with pytest.raises(ValueError, match="repeated"):
        study.panel([*data, data[0]], ["a", "b"])
    with pytest.raises(ValueError, match="unpaired"):
        study.panel([dict(data[0], routes_sha256="x"), *data[1:]], ["a", "b"])
    with pytest.raises(ValueError, match="lost"):
        study.panel([dict(data[0], finished="97"), *data[1:]], ["a", "b"])


@pytest.mark.skipif(not (study.OUT / "summary.json").exists(), reason="study not finished")
def test_committed_summary(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["analyse_margin.py"])
    study.main()
