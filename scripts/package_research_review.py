"""Create a compact author-review package from a fixed allowlist. No private files."""

import argparse
import hashlib
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PAPER = "research/paper"
STUDY = "research/results/robustness/mix_confirmation"
FILES = [
    *(
        f"{PAPER}/{name}"
        for name in (
            "draft.tex",
            "draft.pdf",
            "claims.csv",
            "information.tex",
            "information.pdf",
            "information_claims.csv",
            "highlights.txt",
            "author_review.md",
        )
    ),
    *(f"research/figures/out/F{i}.pdf" for i in (8, 14, 15, 16)),
    *(
        f"{STUDY}/{name}"
        for name in (
            "plan.md",
            "README.md",
            "runs.csv",
            "routes.csv",
            "external.csv",
            "external_no_timeout.csv",
            "inputs.json",
            "contrasts.csv",
            "blocks.csv",
            "screens.csv",
            "claims.csv",
        )
    ),
    "scripts/analyse_mix_confirmation.py",
    "research/results/robustness/information/surface_32.png",
]


def package(target):
    if target.exists():
        raise FileExistsError(target)
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    data = {}
    for name in FILES:
        path = ROOT / name
        committed = subprocess.check_output(
            ["git", "show", revision + ":" + name], cwd=ROOT
        )
        current = path.read_bytes()
        if path.suffix not in (".pdf", ".png"):
            current = current.replace(b"\r\n", b"\n")
        if current != committed:
            raise ValueError("local changes in " + name)
        data[name] = committed
    data["READ-ME.txt"] = (
        "KTDT | working papers for author review\n"
        f"Source https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/tree/{revision}\n"
        "Open research/paper/draft.pdf and research/paper/author_review.md.\n"
        "From this folder run python scripts/analyse_mix_confirmation.py --check (Python 3.11+, NumPy).\n"
        "This verifies the new study from its 1,024 public simulation records. Full runs need the repository and SUMO.\n"
        "For the manuscripts, run pdflatex -halt-on-error draft.tex and pdflatex -halt-on-error information.tex from research/paper.\n"
    ).encode()
    data["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(blob).hexdigest()}  {name}\n"
        for name, blob in sorted(data.items())
    ).encode()
    with ZipFile(target, "x") as archive:
        for name, blob in sorted(data.items()):
            archive.writestr(ZipInfo(name), blob, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        if archive.testzip() or any(archive.read(n) != d for n, d in data.items()):
            raise ValueError("failed archive verification")
    print(len(data), "files verified", revision)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    package(p.parse_args().output)
