"""Storage accounting for the 50-60 GB meaningful corpus (directive v2, M10).

Counts files under the directive §4 roots, dedupes by SHA-256, and writes:
  - docs/STORAGE_REPORT.md  (per-category bytes/files/share/provenance)
  - data/MANIFEST.sha256    (TSV: sha256, bytes, path, category, source,
                             licence, command, date)

Provenance for a file comes from data/provenance.json:
  {"defaults_by_root": {root: {source, licence, command}},
   "files": {relpath: {source, licence, command}}}
Per-file rows override root defaults. A file with empty source or licence
counts against provenance coverage (integrity tests require 100%).

Usage:
  python scripts/storage_report.py [--root REPO] [--target-gb 56]
      [--manifest PATH] [--report PATH] [--check]   # --check: fail if
      # provenance <100%, duplicates exist, or counted total outside 50-60GB
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

GB = 1000 ** 3

# root -> (category label, budget GB from directive §4)
COUNTED_ROOTS: dict[str, tuple[str, float]] = {
    "data/raw": ("A open geospatial raw", 6.0),
    "data/derived": ("B derived terrain/imagery/meshes", 5.0),
    "data/scenarios": ("C SUMO scenario packs", 1.0),
    "data/sim_out": ("D SUMO simulation outputs", 16.0),
    "data/ml": ("E ML datasets", 4.0),
    "data/models": ("E ML models/logs", 3.0),
    "unity/KTDT/Assets": ("F Unity Assets", 6.0),
    "unity/KTDT/Packages": ("F Unity Assets (Packages)", 0.0),
    "unity/KTDT/StreamingAssets": ("G baked replay StreamingAssets", 6.0),
    "builds": ("H Windows player builds", 4.0),
    "renders": ("I rendered video/frames", 6.0),
}

# Patterns to exclude from counted corpus (auxiliary/temporary files)
EXCLUDE_PATTERNS = {
    "*.smoke_stderr.log",
    "*.smoke_stdout.log",
    ".smoke_stderr.log",
    ".smoke_stdout.log",
}

TARGET_MIN_GB = 50.0
TARGET_MAX_GB = 60.0
HARD_STOP_GB = 60.0


@dataclass
class FileRow:
    path: str
    sha256: str
    bytes: int
    category: str
    source: str = ""
    licence: str = ""
    command: str = ""
    duplicate_of: str = ""
    file_type: str = "real"  # real, synthetic, cache


@dataclass
class Report:
    root: Path
    rows: list[FileRow] = field(default_factory=list)
    counted_bytes: int = 0
    total_bytes_all: int = 0
    duplicate_files: int = 0
    provenance_ok: int = 0
    target_gb: float = 56.0
    run_date: str = ""

    @property
    def provenance_pct(self) -> float:
        return 100.0 * self.provenance_ok / len(self.rows) if self.rows else 100.0

    def by_category(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = defaultdict(lambda: {"bytes": 0, "files": 0})
        for row in self.rows:
            if row.duplicate_of:
                continue
            out[row.category]["bytes"] += row.bytes
            out[row.category]["files"] += 1
        return dict(out)


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_provenance(repo_root: Path) -> dict:
    path = repo_root / "data" / "provenance.json"
    if not path.is_file():
        return {"defaults_by_root": {}, "files": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def collect(repo_root: Path, target_gb: float = 56.0) -> Report:
    provenance = load_provenance(repo_root)
    defaults = provenance.get("defaults_by_root") or {}
    per_file = provenance.get("files") or {}
    report = Report(root=repo_root, target_gb=target_gb, run_date=date.today().isoformat())
    seen_sha: dict[str, str] = {}
    for root_rel, (category, _budget) in COUNTED_ROOTS.items():
        root_dir = repo_root / root_rel
        if not root_dir.is_dir():
            continue
        for path in sorted(root_dir.rglob("*")):
            if not path.is_file():
                continue
            # Skip auxiliary/excluded files
            rel = path.relative_to(repo_root).as_posix()
            if any(Path(rel).match(pat) for pat in EXCLUDE_PATTERNS):
                continue
            size = path.stat().st_size
            sha = sha256_of(path)
            row_prov = dict(defaults.get(root_rel) or {})
            # longest matching prefix default also applies (e.g. unity/KTDT/Assets/...)
            row_prov.update(per_file.get(rel) or {})
            
            # Determine if file is synthetic, real, or cache based on path/name
            file_type = "real"
            if "_synthetic" in path.name or "synthetic-placeholder" in str(row_prov.get("source", "")):
                file_type = "synthetic"
            elif ".ktdt_cache" in rel or "cache" in path.name.lower():
                file_type = "cache"
            
            row = FileRow(
                path=rel,
                sha256=sha,
                bytes=size,
                category=category,
                source=str(row_prov.get("source", "") or ""),
                licence=str(row_prov.get("licence", "") or ""),
                command=str(row_prov.get("command", "") or ""),
            )
            row.file_type = file_type  # type: ignore
            if sha in seen_sha:
                row.duplicate_of = seen_sha[sha]
                report.duplicate_files += 1
            else:
                seen_sha[sha] = rel
                report.counted_bytes += size
            report.total_bytes_all += size
            if row.source and row.licence:
                report.provenance_ok += 1
            report.rows.append(row)
    report.rows.sort(key=lambda r: r.path)
    return report


def render_markdown(report: Report) -> str:
    cats = report.by_category()
    budgets = {label: budget for _root, (label, budget) in COUNTED_ROOTS.items()}
    
    # Real/synthetic/cache breakdown
    type_breakdown = defaultdict(lambda: {"bytes": 0, "files": 0})
    for row in report.rows:
        if row.duplicate_of:
            continue
        ft = getattr(row, 'file_type', 'real')
        type_breakdown[ft]["bytes"] += row.bytes
        type_breakdown[ft]["files"] += 1
    
    lines = [
        "# Storage report (directive v2 §4 counting rule)",
        "",
        f"- Generated: {report.run_date} by `python scripts/storage_report.py`",
        f"- Target: {report.target_gb:.0f} GB (counted band "
        f"{TARGET_MIN_GB:.0f}–{TARGET_MAX_GB:.0f} GB, hard stop {HARD_STOP_GB:.0f} GB)",
        f"- **Counted corpus: {report.counted_bytes} B "
        f"({report.counted_bytes / GB:.3f} GB)** of "
        f"{report.target_gb:.0f} GB target "
        f"({100.0 * report.counted_bytes / (report.target_gb * GB):.1f}%)",
        f"- Gold band check: "
        f"{'PASS' if TARGET_MIN_GB * GB <= report.counted_bytes <= TARGET_MAX_GB * GB else 'FAIL (outside 50-60 GB)'}",
        f"- Files counted (deduped): {len(report.rows) - report.duplicate_files} "
        f"({report.duplicate_files} duplicate files excluded)",
        f"- Provenance coverage: {report.provenance_pct:.1f}% "
        f"({report.provenance_ok}/{len(report.rows)} rows with source+licence)",
        f"- Gross bytes under counted roots (before dedupe): {report.total_bytes_all} B",
        "",
        "## Real / Synthetic / Cache breakdown",
        "",
        "| Type | Bytes | GB | Files |",
        "|---|---|---|---|",
    ]
    for ft in ["real", "synthetic", "cache"]:
        entry = type_breakdown.get(ft, {"bytes": 0, "files": 0})
        lines.append(
            f"| {ft} | {entry['bytes']} | {entry['bytes'] / GB:.3f} | {entry['files']} |"
        )
    
    lines += [
        "",
        "## Per-category breakdown",
        "",
        "| Category | Bytes | GB | Files | Budget GB | of budget |",
        "|---|---|---|---|---|---|",
    ]
    for label in budgets:
        entry = cats.get(label, {"bytes": 0, "files": 0})
        budget = budgets[label]
        of_budget = f"{100.0 * entry['bytes'] / (budget * GB):.1f}%" if budget else "—"
        lines.append(
            f"| {label} | {entry['bytes']} | {entry['bytes'] / GB:.3f} | "
            f"{entry['files']} | {budget:.0f} | {of_budget} |"
        )
    lines += [
        "",
        "Manifest: `data/MANIFEST.sha256` (path, SHA-256, bytes, category, "
        "source, licence, producing command). Legacy `data/generated/` "
        "(M0–M9 outputs) is outside the §4 roots and not counted here.",
        "",
    ]
    return "\n".join(lines)


def render_manifest(report: Report) -> str:
    lines = [
        "# KTDT counted-corpus manifest (directive v2 §4/§5)",
        "# columns: sha256<TAB>bytes<TAB>path<TAB>category<TAB>source<TAB>licence<TAB>command<TAB>date",
        f"# generated {report.run_date} by scripts/storage_report.py; counted_bytes={report.counted_bytes}",
    ]
    for row in report.rows:
        dup = f" duplicate_of={row.duplicate_of}" if row.duplicate_of else ""
        lines.append("\t".join([
            row.sha256, str(row.bytes), row.path, row.category,
            row.source, row.licence, row.command + dup, report.run_date,
        ]))
    return "\n".join(lines) + ("\n" if len(lines) > 3 else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--target-gb", type=float, default=56.0)
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if provenance<100%, duplicates, or outside 50-60 GB")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    report = collect(repo_root, target_gb=args.target_gb)
    manifest_path = Path(args.manifest) if args.manifest else repo_root / "data" / "MANIFEST.sha256"
    report_path = Path(args.report) if args.report else repo_root / "docs" / "STORAGE_REPORT.md"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(render_manifest(report), encoding="utf-8")
    report_path.write_text(render_markdown(report), encoding="utf-8")
    print(
        f"counted={report.counted_bytes} B ({report.counted_bytes / GB:.3f} GB) "
        f"files={len(report.rows)} dup={report.duplicate_files} "
        f"provenance={report.provenance_pct:.1f}% target={args.target_gb:.0f}GB"
    )
    print(f"manifest: {manifest_path}")
    print(f"report: {report_path}")
    if args.check:
        problems = []
        if report.provenance_pct < 100.0:
            problems.append(f"provenance {report.provenance_pct:.1f}% < 100%")
        if report.duplicate_files:
            problems.append(f"{report.duplicate_files} duplicate file(s)")
        if not (TARGET_MIN_GB * GB <= report.counted_bytes <= TARGET_MAX_GB * GB):
            problems.append(f"counted {report.counted_bytes / GB:.3f} GB outside 50-60 GB")
        if problems:
            print("CHECK FAIL: " + "; ".join(problems))
            return 1
        print("CHECK PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
