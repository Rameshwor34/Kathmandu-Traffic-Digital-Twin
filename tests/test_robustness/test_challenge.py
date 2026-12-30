"""Challenge the unrestricted envelope independently of its finite-box implementation."""
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import analyse_challenge as audit


def test_infinite_rival_costs_against_exhaustive_clipping_and_beyond():
    rng = np.random.default_rng(702)
    for _ in range(60):
        x = rng.integers(0, 20, (2, 2, 3))
        pending = rng.random(x.shape) < 0.55
        pending[..., 0] = False
        # Every open cell may stay low or take a cost far above any closed cell.
        bits = np.array(list(itertools.product((0, 10000), repeat=int(pending.sum()))))
        panels = np.repeat(x[None], len(bits), axis=0)
        panels[:, pending] += bits
        r = (panels - panels.min(axis=-1, keepdims=True)).sum(axis=2).max(axis=1)
        for b in (1, 2):
            assert audit.unbounded(x, pending, 0, b) == max(r[:, 0] - r[:, b])
        pending[0, 1, 0] = True
        assert np.isinf(audit.unbounded(x, pending, 0, 1))


def test_allocation_cannot_read_unrequested_future_costs():
    z = np.zeros((1, 2, 2, 3, 6), dtype=int)
    z[..., 0] = [2, 6, 8]
    z[..., 1] = 1
    z[..., 2] = [3, 6, 10]
    z[..., 4] = 10
    z[..., 5] = 4000
    first = audit.allocation(z, "ABC", "regret")
    assert first["exposed"] == "A" and first["result"] == "A"
    z[..., 1:, 2] += 999
    assert audit.allocation(z, "ABC", "regret") == first
    z[..., 3] = 1
    assert audit.allocation(z, "ABC", "regret")["result"] == "unresolved"


def test_original_uncapped_results_and_new_records():
    audit.main()
    index, groups = audit.collect()
    assert len(groups) == 4 and all(len(g) == 576 for g in groups.values())
    x = audit.panel(index, 300, audit.ARMS)
    for r in audit.read(audit.OLD / "uncapped.csv"):
        if r["city"] == "kt":
            part = [x, *np.split(x, 2, axis=1)][int(r["block"])]
            b = audit.ARMS.index(audit.CODES[r["rival"]])
            gap = audit.unbounded(part[..., 2].sum(axis=2), part[..., 3].any(axis=2), 2, b)
            assert gap / (2000 * part.shape[1]) == pytest.approx(float(r["sharp_gap_s"]), abs=1e-6)
    for policy in ("regret", "fewest"):
        result = audit.allocation(x, audit.ARMS, policy)
        assert (result["jobs"], result["result"]) == (123, "A")
    with pytest.raises(ValueError):
        audit.audit_run(dict(groups[-1, "A"][0], end_all_teleports="1"))
