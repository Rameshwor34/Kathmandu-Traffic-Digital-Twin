"""Adversarial checks for the late-stage controller selection review."""
import csv
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import review_selection as review


@pytest.mark.parametrize("seed", [11, 37, 95])
def test_sharp_bound_matches_joint_enumeration(seed):
    rng = np.random.default_rng(seed)
    lo = rng.integers(0, 10, (2, 2, 3)).astype(float)
    hi = lo + rng.integers(0, 6, lo.shape)
    # Enumerate all 4096 corners, recomputing the five operations independently:
    # draw minimum, difference, draw average, case maximum, pair gap.
    bits = np.array(list(itertools.product((0, 1), repeat=lo.size))).reshape(-1, *lo.shape)
    corners = lo + bits * (hi - lo)
    m = (corners - corners.min(axis=3, keepdims=True)).mean(axis=2).max(axis=1)
    for a, b in itertools.permutations(range(3), 2):
        gap = review.worst_gap(lo, hi, a, b).max()
        assert gap == pytest.approx(max(m[:, a] - m[:, b]))


def test_shared_reference_tighter_than_separate_bounds():
    lo = np.array([[[10., 12., 0.]]])
    hi = np.array([[[11., 12., 12.]]])
    # Third arm may set the reference, yet cannot affect either paired gap.
    assert review.worst_gap(lo, hi, 0, 1).max() == -1
    assert review.worst_gap(lo, lo, 0, 1).max() == -2


def test_cross_block_selection_preserves_ties_and_cannot_see_test():
    x = np.ones((9, 32, 5))
    x[:, :16, 2:4] = 0
    x[:, 16:, 4] = 0
    rows = list(review.selections(x, {}))
    first = [r for r in rows if r["train"] == 1]
    assert len(first) == 6 and {r["choice"] for r in first} == {"actuated", "max_pressure"}
    assert all(r["held_wins"] == 0 and r["held_max_regret_s"] == 1 for r in first)
    assert all(r["choice"] == "webster_nominal" for r in rows if r["train"] == 2)
    assert review.scores(x[:, :16])["wins"].tolist() == [0, 0, 72, 72, 0]


@pytest.mark.parametrize("key,bad", [("seed", "1177"), ("routes_sha256", "0"*64),
                                      ("cohort", "0"), ("finished", "-1"), ("mean_delay_s", "nan")])
def test_invalid_pairs_fail(key, bad):
    with (review.DATA / "r2/runs_low.csv").open() as f:
        rows = list(csv.DictReader(f))
    rows[0][key] = bad
    with pytest.raises(ValueError, match="mismatch|unpaired|invalid"):
        review.frame(rows, "low", {}, (*review.ARMS, "webster_informed"))


def test_review_reproduces_and_agrees_with_previous_analysis():
    review.verify()
    with (review.OUT / "risk.csv").open() as f:
        reference = {(r["tier"], r["miss_pct"]): r for r in csv.DictReader(f)
                     if r["network"] == "mapped" and r["check"] == "pooled"}
    with (review.OUT / "pooled.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 45
    for r in rows:
        old = reference[r["tier"], r["loss_pct"]]
        assert float(r["max_regret_s"]) == pytest.approx(float(old[r["arm"]+"_s"]), abs=0.000006)
    with (review.OUT / "residual.csv").open() as f:
        panel = list(csv.DictReader(f))
    for cap, count in [(0, 9), (300, 7), (1200, 5), (3600, 2)]:
        robust = {k: max(float(t["max_gap_s"]) for t in panel
                         if (t["tier"], t["loss_pct"]) == k and int(t["cap_s"]) == cap) < 0
                  for k in reference}
        assert sum(robust.values()) == count


def test_replay_evidence_separates_geometry_and_loss():
    with (review.OUT / "replays.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 14
    flagged = [r for r in rows if r["detector_warnings"]]
    assert [r["geometry"] for r in flagged] == ["apart", "imagery", "imagery"]
    assert all("296319783/9" in r["detector_warnings"] for r in flagged)
    assert all(r["setting"].startswith("actuated") and r["loss_pct"] == "0" for r in flagged)


def test_manuscript_selection_tables_match_recomputed_cells():
    paper = (review.OUT.parent / "draft.tex").read_text(encoding="utf8")
    _, tables = review.audit()
    assert all(label in paper for label in ("R12", "R13", "R14", "R15"))
    short = {"actuated": "A", "max_pressure": "P"}

    def rows(header):
        body = paper.split(header, 1)[1].split(r"\bottomrule", 1)[0]
        return [[cell.strip().replace("$", "") for cell in line[:-2].split("&")]
                for line in body.splitlines() if line.endswith(r"\\") and "& 0." in line]

    choices = rows("Choice on blocks 1 / 2")
    residual = rows(r"Choice & $H=0$")
    assert len(choices) == len(residual) == 9
    for i, (choice, extra) in enumerate(zip(choices, residual, strict=True)):
        rate, tier = 10 * (i // 3), review.TIERS[i % 3]
        key = (rate, tier)

        def group(name):
            return [r for r in tables[name] if (r["loss_pct"], r["tier"]) == key]

        prefix = [str(rate) + r"\%" if i % 3 == 0 else "", f"{(i % 3 + 1)/10:.2f}"]
        holds = {(r["rule"], r["train"]): r for r in group("held_out")}
        selected = ["/".join(short[holds[rule, b]["choice"]] for b in (1, 2))
                    for rule in ("wins", "mean_delay_s", "max_regret_s")]
        scored = [" / ".join(f"{holds[rule, b]['held_max_regret_s']:.1f}" for b in (1, 2))
                  for rule in ("wins", "max_regret_s")]
        assert choice == prefix + selected + scored
        pairs = group("residual")
        gaps = [max(r["max_gap_s"] for r in pairs if r["cap_s"] == h)
                for h in (0, 300, 1200, 3600)]
        assert extra == prefix + [short[pairs[0]["baseline"]]] + [f"{g:+.2f}" for g in gaps]
