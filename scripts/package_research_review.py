"""Create a compact author-review package from a fixed allowlist. No private files."""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PAPER = "research/paper"
STUDY = "research/results/robustness/mix_confirmation"
PLOT_INPUTS = [
    "scripts/plot_robustness.py",
    "research/results/s8/summary.csv",
    *(
        f"research/results/robustness/{name}.csv"
        for name in ("r1/confirmation", "r2/leaders", "r2/arms", "r3/arms")
    ),
]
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
    *PLOT_INPUTS,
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
    # Generated figures are ignored by Git. Regenerate from the selected revision
    # in isolation so unrelated local outputs cannot enter the archive.
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for name in PLOT_INPUTS:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data[name])
        subprocess.run([sys.executable, PLOT_INPUTS[0]], cwd=root, check=True)
        for i in (8, 14, 15, 16):
            name = f"research/figures/out/F{i}.pdf"
            data[name] = (root / name).read_bytes()
    data["READ-ME.txt"] = (
        "KTDT | working papers for author review\n"
        f"Source https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/tree/{revision}\n"
        "Open research/paper/draft.pdf and research/paper/author_review.md.\n"
        "From this folder run python scripts/analyse_mix_confirmation.py --check (Python 3.11+, NumPy).\n"
        "This verifies the new study from its 1,024 public simulation records. Full runs need the repository and SUMO.\n"
        "To regenerate the four supplied charts, run python scripts/plot_robustness.py with NumPy and Matplotlib.\n"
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
