"""The paper ledger must match an independent recomputation and be cited in the draft."""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_ledger_matches_recomputation_and_every_new_claim_is_cited(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(ROOT / "scripts"), *sys.path])
    import review_robustness as review

    with (ROOT / "research/paper/claims.csv").open(encoding="utf-8", newline="") as stream:
        ledger = {r["claim_id"]: r for r in csv.DictReader(stream)}
    assert len(ledger) == 70
    for row in review.claims():
        assert {k: str(v) for k, v in row.items()} == ledger[row["claim_id"]]
    draft = (ROOT / "research/paper/draft.tex").read_text(encoding="utf-8")
    cited = set(re.findall(r"C\d{3}", draft))
    assert cited <= set(ledger)
    assert {f"C{i:03d}" for i in range(36, 71)} <= cited
