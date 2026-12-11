"""Directive v2 §13 acceptance audit (M10 skeleton).

Prints PASS/FAIL per acceptance item with evidence, exit 1 while any item
fails. Each item flips to PASS only when its evidence exists on disk —
this script never fabricates results (precedence §14: honesty first).

Usage: python -m ktdt.audit [--root REPO] [--target-gb 56]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

GB = 1000 ** 3


def _parquet_count(repo: Path) -> int:
    sim_out = repo / "data" / "sim_out"
    return sum(1 for _ in sim_out.rglob("*.parquet")) if sim_out.is_dir() else 0


def _check_git_clean_and_pushed(repo: Path) -> tuple[bool, str]:
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True
    )
    dirty = bool(status.stdout.strip())
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True
    ).stdout.strip()
    origin = subprocess.run(
        ["git", "rev-parse", "origin/main"], cwd=repo, capture_output=True, text=True
    ).stdout.strip()
    ok = (not dirty) and head == origin and bool(head)
    return ok, f"clean={not dirty} HEAD={head[:7]} origin/main={origin[:7]}"


def audit(repo: Path, target_gb: float) -> list[tuple[str, bool, str]]:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_storage_report", repo / "scripts" / "storage_report.py"
    )
    storage = importlib.util.module_from_spec(spec)
    sys.modules["_storage_report"] = storage
    spec.loader.exec_module(storage)
    report = storage.collect(repo, target_gb=target_gb)
    counted_ok = (
        50 * GB <= report.counted_bytes <= 60 * GB
        and report.provenance_pct >= 100.0
        and report.duplicate_files == 0
    )

    unity_project = repo / "unity" / "KTDT"
    compile_log = repo / "logs" / "unity_compile.log"
    compile_ok = compile_log.is_file() and "error CS" not in compile_log.read_text(
        encoding="utf-8", errors="ignore"
    ) and '"success": true' in compile_log.read_text(encoding="utf-8", errors="ignore")
    builds = list((repo / "builds").rglob("*.exe")) if (repo / "builds").is_dir() else []

    goldens = repo / "tests" / "fixtures" / "protocol_v1"
    golden_ok = goldens.is_dir() and len(list(goldens.glob("*.bin"))) >= 4
    dotnet_marker = repo / "unity" / "KtdtProtocol" / "TEST_RESULTS.txt"

    docs_ok = all(
        (repo / name).is_file()
        for name in (
            "README.md", "docs/CHECKPOINT.md", "docs/DECISIONS.md",
            "docs/STORAGE_BUDGET.md", "docs/LICENSE_REVIEW.md",
            "protocol/README.md",
        )
    )
    git_ok, git_evidence = _check_git_clean_and_pushed(repo)

    return [
        (
            "1 corpus 50-60GB, provenance 100%, no duplicates",
            counted_ok,
            f"{report.counted_bytes / GB:.3f} GB, provenance {report.provenance_pct:.1f}%, "
            f"duplicates {report.duplicate_files}",
        ),
        (
            "2 Unity headless compile + EditMode/PlayMode + Windows build smoke",
            bool(compile_ok and builds),
            f"compile_log={'yes' if compile_log.is_file() else 'no'}, build_exes={len(builds)}",
        ),
        (
            "3 Unity renders live protocol + replays .ktdt with seeking",
            False,
            "needs Unity editor run logs in renders/ (M15/M16)",
        ),
        (
            "4 valley scenarios/sweeps, Parquet outputs, figures regenerable",
            _parquet_count(repo) > 0,
            f"parquet files under data/sim_out: {_parquet_count(repo)}",
        ),
        (
            "5 GNN + RL experiments with measured numbers (synthetic-labelled)",
            (repo / "data" / "models").is_dir()
            and any((repo / "data" / "models").rglob("*"))
            if (repo / "data" / "models").is_dir()
            else False,
            "needs data/models artefacts (M18)",
        ),
        (
            "6 protocol contract: Python + dotnet + Unity goldens",
            bool(golden_ok and dotnet_marker.is_file()),
            f"golden bins={len(list(goldens.glob('*.bin'))) if goldens.is_dir() else 0}, "
            f"dotnet_results={'yes' if dotnet_marker.is_file() else 'pending .NET SDK/editor'}",
        ),
        (
            "7 pytest >1028, no unexplained skips, green",
            False,
            "audit does not run pytest itself; run the suite and record count in CHECKPOINT (M20)",
        ),
        (
            "8 docs current + real screenshots in docs/img",
            bool(docs_ok and (repo / "docs" / "img").is_dir() and any((repo / "docs" / "img").glob("*")))
            if (repo / "docs" / "img").is_dir()
            else False,
            "docs core present=" + str(docs_ok) + "; screenshots pending real builds (M19/M20)",
        ),
        (
            "9 pushed to origin/main, clean history, private repo",
            git_ok,
            git_evidence + "; privacy set server-side (private repo, M0)",
        ),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--target-gb", type=float, default=56.0)
    args = parser.parse_args(argv)
    repo = Path(args.root).resolve()
    results = audit(repo, args.target_gb)
    passed = 0
    for label, ok, evidence in results:
        print(f"{'PASS' if ok else 'FAIL'}  {label}  — {evidence}")
        passed += 1 if ok else 0
    print(f"audit: {passed}/{len(results)} PASS (target {args.target_gb:.0f} GB)")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
