"""Scheduled, admitted, censored and paired elapsed times on fresh demand."""
import io
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_horizon as study


def test_offline_agreement():
    study.verify()


def test_elapsed_accounts_for_pre_entry_wait_and_nonentry():
    f = io.BytesIO(b"""<tripinfos>
      <tripinfo id="a" depart="2" departDelay="1.50" arrival="7" duration="5" timeLoss="1.2"/>
      <tripinfo id="b" depart="3" departDelay="1" arrival="-1" duration="7" timeLoss="5"/>
      <tripinfo id="outside_cohort"/>
    </tripinfos>""")
    x = study.tripinfo(f, {"a":50, "b":200, "c":300}, 1000)
    assert x.tolist() == [[270,650,2], [600,800,1], [700,700,0]]
    full, early = study.summarize({}, x, np.array([True,True,False]))
    assert (full["cohort"], full["finished"], full["unfinished"], full["outside"]) == (3,1,1,1)
    assert full["elapsed_cs"] == 2150 and full["finished_elapsed_cs"] == 650
    assert full["elapsed_p95_cs"] == 800 and early["elapsed_cs"] == 1450


def test_invalid_departure():
    f = io.BytesIO(b"""<tripinfos>
      <tripinfo id="a" depart="4" departDelay="1.50" arrival="7" duration="3" timeLoss="1.2"/>
    </tripinfos>""")
    with pytest.raises(ValueError, match="departure mismatch"):
        study.tripinfo(f, {"a":50}, 1000)


def test_outcome_and_matching_faults():
    runs, pairs = (study.read(study.OUT/f) for f in ("horizon_runs.csv", "horizon_pairs.csv"))
    with pytest.raises(ValueError, match="XML delay"):
        study.table([dict(runs[0], delay_cs="999999999", finished_delay_cs="999999999"),
                     *runs[1:]], pairs)
    with pytest.raises(ValueError, match="matched counts"):
        study.table(runs, [dict(pairs[0], equal="999999999"), *pairs[1:]])


def test_distributions_and_example():
    rows = study.read(study.OUT/"horizon_runs.csv")
    pairs = study.read(study.OUT/"horizon_pairs.csv")
    tables = study.table(rows, pairs)
    example = {r["arm"]:r for r in rows if r["seed"] == "180043"
               and r["horizon"] == "7200" and r["cutoff"] == "2400"}
    a, p = example["A"], example["P30"]
    assert a["cohort"] == a["finished"] == p["finished"] == "868"
    assert round((int(a["elapsed_cs"])-int(p["elapsed_cs"]))/86800,2) == -5.49
    assert (int(a["elapsed_p95_cs"])-int(p["elapsed_p95_cs"]))/100 == 9.8
    contrast = next(r for r in pairs if r["seed"] == "180043"
                    and r["horizon"] == "7200" and r["metric"] == "elapsed")
    assert [int(contrast[k]) for k in ("a_lower", "p_lower", "equal")] == [404,425,39]
    checks = [r for r in tables["horizon_conflicts.csv"] if r["horizon"] == 7200
              and r["metric"] == "elapsed" and r["arm"] == "A"]
    assert [r["lower_mean_both"] for r in checks] == [12,6,6]
    assert checks[0]["both_complete"] == 12 and checks[0]["both_complete_zero_teleports"] == 7
