"""Rebuild the follow-up directly from the public evidence bundle."""

import csv
import io
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_mix_confirmation as review


def test_published_check_and_ledger():
    output = review.render()
    for name, data in output.items():
        assert (review.OUT / name).read_text(encoding="utf8") == data
    assert len(list(csv.DictReader(io.StringIO(output["blocks.csv"])))) == 256
    draft = (review.ROOT / "research/paper/draft.tex").read_text(encoding="utf8")
    for r in csv.DictReader(io.StringIO(output["claims.csv"])):
        assert r["claim_id"] in draft


def test_paired_formula_and_direction():
    r = review.inputs("runs.csv")
    records = [
        x for x in r if x["scenario"] == "primary" and x["pattern"] == "balanced"
    ]
    v = review.contrast(records[::-1])
    assert v.shape == (40, 3)
    means = {
        (m, a): np.mean(
            [
                float(x["mean_delay_s"])
                for x in records
                if x["mix"] == m and x["family"] == a
            ]
        )
        for m in ("45", "69")
        for a in review.ARMS
    }
    d = [means[m, "actuated"] - means[m, "max_pressure"] for m in ("45", "69")]
    np.testing.assert_allclose(v.mean(axis=0), [*d, d[1] - d[0]])
    np.testing.assert_allclose(v[:, 2], v[:, 1] - v[:, 0])


@pytest.mark.parametrize(
    "key,val,error",
    [
        ("cohort", "0", "accounting"),
        ("routes_sha256", "bad", "route"),
        ("mean_delay_s", "nan", "delay"),
        ("setting", "changed", "settings"),
    ],
)
def test_refuse_unpaired_or_invalid(key, val, error):
    rows = review.inputs("runs.csv")
    rows[0][key] = val
    with pytest.raises(ValueError, match=error):
        review.audit(rows, review.inputs("routes.csv"), review.inputs("external.csv"))


def test_no_inference_from_partial_data_or_bad_signal():
    rows = review.inputs("runs.csv")
    args = review.inputs("routes.csv"), review.inputs("external.csv")
    with pytest.raises(ValueError):
        review.summarize(rows[:-1], *args)
    rows[0]["collisions"] = "1"
    with pytest.raises(ValueError, match="invalid runs"):
        review.summarize(rows, *args)


def test_bootstrap_resamples_joint_seed_vectors():
    m = np.arange(40)[:, None] * np.array([[1, 1, 2, 0, 1, 2]])
    q = review.bootstrap(m)
    np.testing.assert_allclose(q[:, 0], q[:, 1])
    np.testing.assert_allclose(q[:, 2], 2 * q[:, 0])
    assert not q[:, 3].any()
    assert q[0, 0] < 19.5 < q[1, 0]


def test_switch_requires_all_three_strict_conditions():
    assert review.decide([-2, 1, 1], [-1, 3, 5]) == "switch"
    assert review.decide([-2, 1, 1], [0, 3, 5]) == "relative shift only"
    assert review.decide([-2, 1, 0], [-1, 3, 5]) == "unconfirmed"


def test_independent_trip_accounting():
    from check_mix_tripinfo import reconstruct

    record = b'<tripinfo id="a" arrival="650" timeLoss="2" departDelay="3"/>'
    unfinished = b'<tripinfo id="b" arrival="-1" timeLoss="4" departDelay="1"/>'
    stream = io.BytesIO(b"<out>" + record + unfinished + b"</out>")
    done, stalled, missing, mean = reconstruct({"a": 600, "b": 750, "c": 2300}, stream)
    assert (done, stalled, missing) == (1, 1, 1)
    assert mean == pytest.approx((5 + 5 + 1300) / 3)
    with pytest.raises(ValueError, match="repeated trip"):
        reconstruct({"a": 600}, io.BytesIO(b"<out>" + record * 2 + b"</out>"))


def test_timeout_requires_same_external_input():
    data = review.inputs("external_no_timeout.csv")
    data[0]["routes_sha256"] = "changed"
    with pytest.raises(ValueError, match="external pairing"):
        review.summarize(
            review.inputs("runs.csv"),
            review.inputs("routes.csv"),
            review.inputs("external.csv"),
            data,
        )


def test_highlights_and_mapped_sensitivity():
    highlights = (
        (review.ROOT / "research/paper/highlights.txt")
        .read_text(encoding="utf8")
        .splitlines()
    )
    assert 3 <= len(highlights) <= 5 and all(0 < len(h) <= 85 for h in highlights)
    diagnostics = review.inputs("screens.csv")
    assert {r["case"] for r in diagnostics if int(r["diagnostic_only"])} == {
        "geometry",
        "joint",
    }
    assert all(
        int(r["teleports"]) == 0
        for r in diagnostics
        if r["case"].endswith("no_timeout")
    )
