"""Exercise overlapping options, pairing, split isolation and unfinished tails."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import partial_repair as study


def test_reproduction():
    study.verify()


def test_shared_fallback_cancels_even_with_open_trips():
    x = {k: np.array([[c, 0.5], [c, 0.2]]) for k, c in
         dict(N=2, A20=2, A10=3, W0=2).items()}
    r = study.compare(x, np.array([0, 1]), 20, 0, True)
    assert r["actions"] == "N/N/N|N/N/N"
    assert r["lo_1200"] == r["hi_1200"] == 0


def test_holdout_can_lose_and_cannot_inform_training():
    x = {k: np.array([[a, 0.1], [b, 0.2]]) for k, (a, b) in
         dict(N=(5, 5), A20=(9, 9), A10=(6, 6), W0=(10, 1)).items()}
    r = study.compare(x, np.array([0, 1]), 20, 0, True)
    assert r["actions"] == "N/W0/N|N/N/N"
    assert r["timing_s"] == -2.5
    assert r["lo_300"] == pytest.approx(-17.5)
    assert r["hi_300"] == pytest.approx(12.5)


def test_refuse_mismatched_routes(monkeypatch):
    original = study.read

    def corrupt(path):
        rows = original(path)
        if path.name == "runs_10_low.csv":
            rows[0]["routes_sha256"] = "bad"
        return rows

    monkeypatch.setattr(study, "read", corrupt)
    with pytest.raises(ValueError, match="unpaired"):
        study.corridor("low")


def test_external_positive_difference_does_not_mean_timing_used():
    panel, _ = study.external("cologne1")
    check = study.external_splits(panel, 30, 10)
    assert check["split_min"] < 0 < check["split_max"]
    assert check["splits_using_timing"] == 0


def test_page_six_claims():
    import csv

    rows = [r for r in csv.DictReader(study.generate().splitlines()) if r["mode"] == "held"]
    corridor = [r for r in rows if r["lo_300"]]
    external = [r for r in rows if r["split_min"]]
    assert (len(corridor), len(external)) == (60, 40)
    for lo, hi, timing, repair in [
        ("difference_s", "difference_s", 19, 40),
        ("lo_300", "hi_300", 16, 34),
        ("lo_1200", "hi_1200", 4, 21),
    ]:
        assert sum(float(r[lo]) > 0 for r in corridor) == timing
        assert sum(float(r[hi]) < 0 for r in corridor) == repair
    assert all(r["splits_using_timing"] == "0" and
               -1.1 < float(r["split_min"]) <= float(r["split_max"]) < 1.1 for r in external)
    worked = [r for r in corridor if r["study"] == "high" and r["miss_pct"] == "40"]
    assert all(r["actions"] == "N/W{0}/A30|N/W{0}/A30".format(r["error_pct"]) for r in worked)
    for key, values in [
        ("timing_s", [23.42, 23.80, 21.17, 15.02]),
        ("repair_s", [16.37]*4),
        ("difference_s", [7.05, 7.44, 4.80, -1.35]),
        ("lo_300", [2.52, 2.97, 0.27, -5.90]),
        ("hi_300", [12.28, 12.67, 10.03, 3.88]),
    ]:
        assert [round(float(r[key]), 2) for r in worked] == values
