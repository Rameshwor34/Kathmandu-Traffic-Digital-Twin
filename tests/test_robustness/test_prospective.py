"""Check the fresh trial and reject mismatched inputs, phase swaps and look-ahead."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_prospective as study


def test_offline_reproduction():
    study.verify()


def test_shared_reference_example():
    low = np.array([[[5, 7, 0]]])
    high = np.array([[[5, 7, 9]]])
    assert study.worst_gap(low, high, 0, 1).item() == -2
    assert study.ac.unbounded(low, high > low, 0, 1) == -2


def test_faults():
    rows = list(study.ac.read(study.OUT / "runs.csv"))
    trace = list(study.ac.read(study.OUT / "trace.csv"))
    z, phases = study.panel(rows)
    with pytest.raises(ValueError, match="trace"):
        study.replay(z, phases, [dict(trace[0], revealed="1"), *trace[1:]])
    with pytest.raises(ValueError, match="missing stop"):
        study.replay(z, phases, trace[:-1])
    with pytest.raises(ValueError, match="pairing"):
        study.panel([dict(rows[0], routes_sha256="00"*32), *rows[1:]])
    key = next(k for k, v in phases.items() if v != "complete")
    phases[key] = "audit" if phases[key] == "decision" else "decision"
    with pytest.raises(ValueError, match="batch"):
        study.replay(z, phases, trace)

def test_unrequested_outcomes_cannot_change_stop():
    # Synthetic one-case panel. F finishes after one extension, C stays masked.
    z = np.zeros((1, 1, 2, 5, 6), dtype=np.int64)
    z[..., 0] = [1000, 3000, 4000, 5000, 6000]
    z[..., 2] = z[..., 0]
    z[0, 0, 0, :2, 1] = 1
    z[0, 0, 0, 0, 2] = 2000
    phases = {(0, 0, 0, 0): "decision", (0, 0, 0, 1): "audit"}
    trace = [dict(revealed="0", candidate="F", gap_s="inf", action="F"),
             dict(revealed="1", candidate="F", gap_s="-1.5", action="certify")]
    for cost, remaining in [(3000, 0), (900000, 1)]:
        z[0, 0, 0, 1, 2:4] = cost, remaining
        study.replay(z, phases, trace)


def test_cap_witness_matches_exhaustive_corners():
    from itertools import product

    z = np.zeros((2, 1, 2, 5, 6), dtype=np.int64)
    z[..., 4] = 10
    z[0, 0, :, :, 2] = [1000, 3000, 6000, 7000, 8000]
    z[1, 0, :, :, 2] = [3000, 2500, 4000, 5000, 6000]
    z[0, 0, 0, 0, 3] = 2
    z[1, 0, 1, 0, 3] = 1
    z[0, 0, 0, 1, 3] = 5
    z[1, 0, 0, 2, 3] = 1
    rows = list(study.sensitivity(z))
    assert [r["cap_s"] for r in rows if r["cap_s"] <= 10] == [0, 9, 10]
    for row in rows:
        gaps = []
        for bits in product((0, 1), repeat=4):
            data = z[..., 2].astype(float) / 1000
            for key, bit in zip(zip(*np.nonzero(z[..., 3])), bits, strict=True):
                data[key] += bit * row["cap_s"] * z[key][3] / 10
            scores = data.mean(axis=2)[:, 0]
            regrets = (scores - scores.min(axis=1, keepdims=True)).max(axis=0)
            gaps.append(regrets[0] - min(regrets[1:]))
        assert row["gap_s"] == pytest.approx(max(gaps))
