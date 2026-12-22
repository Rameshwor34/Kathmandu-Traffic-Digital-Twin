"""Keep reference redistribution limited to the project-approved files."""

import csv
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "research/literature_review"


def test_public_paper_allowlist():
    with (LIBRARY / "papers.csv").open(encoding="utf-8-sig", newline="") as stream:
        papers = list(csv.DictReader(stream))
    assert len(papers) == len({p["id"] for p in papers}) == 40
    approved = {p["id"] + ".pdf" for p in papers if p["commit_pdf"] == "yes"}
    rules = (LIBRARY / "papers/.gitignore").read_text(encoding="utf-8").splitlines()
    assert "*.pdf" in rules
    assert len(approved) == 8
    assert {r[1:] for r in rules if r.startswith("!")} == approved
    assert all(p["licence"].startswith("CC BY") for p in papers if p["commit_pdf"] == "yes")
    manuscript = (LIBRARY / "papers/osorio2019od.pdf").read_bytes()
    assert manuscript.startswith(b"%PDF-") and b"%%EOF" in manuscript[-1024:]
