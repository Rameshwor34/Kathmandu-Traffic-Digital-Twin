"""Check counts, controller pairing, XML lifecycle and class summaries."""
import gzip
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_classes as study


def test_offline_class_reproduction():
    study.verify()


def test_matched_records_and_open_leader():
    cohort = {x: ("motorcycle", 60000) for x in "abcde"}
    a = dict(a=(10, "closed"), b=(20, "closed"), c=(30, "closed"),
             d=(90, "unfinished"), e=(100, "closed"))
    p = dict(a=(15, "outside"), b=(5, "closed"), c=(30, "closed"),
             d=(95, "closed"), e=(99, "unfinished"))
    got = study.aggregate(cohort, {"A": a, "P30": p})["motorcycle"]
    assert (got["A_lower"], got["P30_lower"], got["ties"]) == (2, 2, 1)
    assert (got["A_lower_closed"], got["P30_lower_closed"]) == (1, 1)
    assert (got["A_saved_cs"], got["P30_saved_cs"]) == (10, 16)
    assert (got["A_unfinished"], got["P30_unfinished"], got["P30_outside"]) == (1, 1, 1)


def test_record_uninserted_at_stop_and_reject_wrong_type(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "CACHE", tmp_path)
    folder = tmp_path / "1/A"
    folder.mkdir(parents=True)
    cohort = {"one": ("bus", 70000), "two": ("truck", 77501), "three": ("tempo", 77000)}
    r = dict(seed="1", arm="A", phase="decision", end_stop_s="7200")
    with gzip.open(folder / "7200.xml.gz", "wt") as f:
        f.write('<tripinfos><tripinfo id="one" vType="bus" arrival="1320" '
                'timeLoss="1.23" departDelay="4.50"/>'
                '<tripinfo id="three" vType="tempo" arrival="-1" '
                'timeLoss="9.90" departDelay="5.01"/></tripinfos>')
    assert study.records(r, cohort) == {"one": (573, "closed"), "two": (642499, "outside"),
                                       "three": (1491, "unfinished")}
    with pytest.raises(ValueError, match="type mismatch"):
        study.records(r, dict(cohort, one=("tempo", 70000)))


def test_reject_mismatches_and_artificial_cohort_shifts():
    runs = study.read(study.RUNS)
    for r in runs:
        if r["arm"] == "P30":
            r["routes_sha256"] = "different"
            break
    with pytest.raises(ValueError, match="pair routes"):
        study.panel(runs)
    runs = study.panel(study.read(study.RUNS))
    rows = study.read(study.REVIEW / "classes.csv")
    with pytest.raises(ValueError, match="incomplete class"):
        study.validate(runs, rows[:-1])
    with pytest.raises(ValueError, match="matched counts"):
        study.validate(runs, [dict(rows[0], ties="20000"), *rows[1:]])
    inflated = {a+"_cost_cs": str(int(rows[0][a+"_cost_cs"])+100000) for a in study.ARMS}
    with pytest.raises(ValueError, match="run mean"):
        study.validate(runs, [dict(rows[0], **inflated), *rows[1:]])


def test_class_results_and_no_completion_cap_majorities():
    rows = study.read(study.REVIEW / "class_summary.csv")
    total = [r for r in rows if r["block"] == "0"]
    assert [r["vehicle_type"] for r in total] == list(study.TYPES)
    assert sum(int(r["vehicles"]) for r in total) == 144941
    assert [sum(int(r[f]) for r in total) for f in (
        "A_unfinished", "A_outside", "P30_unfinished", "P30_outside")] == [54, 0, 70, 80]
    assert [round(float(r["pooled_P30_minus_A_s"]), 2) for r in total] == [
        19.49, 19.33, 18.05, 34.04, 24.57]
    assert [round(float(r["equal_schedule_P30_minus_A_s"]), 2) for r in total] == [
        12.55, 12.25, 13.48, 17.20, 13.08]
    assert all(float(r["pooled_P30_minus_A_s"]) > 0 and
               float(r["equal_schedule_P30_minus_A_s"]) > 0 for r in rows)
    for r, arm, minimum in zip(total, ["P30"]*3 + ["A"]*2, [32657, 18480, 7013, 7656, 7334]):
        assert 2*int(r[arm+"_lower_closed"]) == 2*minimum > int(r["vehicles"])
    motorcycles = [r for r in rows if r["vehicle_type"] == "motorcycle"]
    assert [r["P30_lower"] for r in motorcycles] == ["32657", "16811", "15846"]
    assert [r["A_lower"] for r in motorcycles] == ["32172", "16217", "15955"]
