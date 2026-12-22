"""Data inventory: provenance, duplicates and data labels for the counted roots.

Counts files under the counted roots, dedupes by SHA-256, gives every file a
data label (observed / derived / simulated / synthetic / superseded / project /
cache) and writes:
  - docs/STORAGE_REPORT.md  (per-label and per-category bytes/files, provenance)
  - data/MANIFEST.sha256    (TSV: sha256, bytes, path, category, label, source,
                             licence, command, date)

Provenance for a file comes from data/provenance.json:
  {"defaults_by_root":   {root: {source, licence, command[, label]}},
   "defaults_by_prefix": {path prefix: {source, licence, command[, label]}},
   "files":              {relpath: {source, licence, command[, label]}}}
Root defaults apply first, then every matching prefix (shorter first, so the
longest wins key by key), then the per-file row. A file with empty source or licence counts against provenance coverage
(integrity tests require 100%).

Labels (S4, audit finding A4; first matching rule wins):
  cache       .ktdt_cache paths or "cache" in the file name
  synthetic   "_synthetic" in the name, a source that says synthetic, or a
              sibling *manifest*.json whose source is "synthetic-placeholder"
  superseded  under a SUPERSEDED_PREFIXES entry (kept, never used for results)
  <explicit>  a "label" given in provenance.json
  by root     data/raw -> observed; data/derived -> derived (products of
              observed sources); data/scenarios, data/sim_out, StreamingAssets,
              renders, builds -> simulated; Unity Assets/Packages -> project
The 50-60 GB storage target is retired (DECISIONS ADR S2) and is not reported.

Usage:
  python scripts/storage_report.py [--root REPO] [--manifest PATH]
      [--report PATH] [--check]   # --check: fail if provenance <100% or
      # unexpected duplicates exist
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

# Kept for callers (ktdt.audit, build_all); the target itself is retired (DECISIONS ADR S2).
TARGET_MIN_GB = 50.0
TARGET_MAX_GB = 60.0
HARD_STOP_GB = 60.0

# root -> (category label, retired M10 budget GB; budgets are no longer reported)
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

LABELS: dict[str, str] = {
    "observed": "raw observed data (OSM extracts, satellite/DEM downloads) as acquired",
    "derived": "products computed from observed sources (may embed model assumptions; see source)",
    "simulated": "model outputs (SUMO runs, scenario packs, replays); NOT observed traffic",
    "synthetic": "placeholders or fallbacks; never observed, never valid for results",
    "superseded": "kept for the record but invalid for any result (reason in SUPERSEDED_PREFIXES)",
    "project": "repo-authored files (code, configuration, Unity assets)",
    "cache": "rebuildable cache",
}

ROOT_LABELS: dict[str, str] = {
    "data/raw": "observed",
    "data/derived": "derived",
    "data/scenarios": "simulated",
    "data/sim_out": "simulated",
    "data/ml": "derived",
    "data/models": "derived",
    "unity/KTDT/Assets": "project",
    "unity/KTDT/Packages": "project",
    "unity/KTDT/StreamingAssets": "simulated",
    "builds": "simulated",
    "renders": "simulated",
}

SUPERSEDED_PREFIXES: dict[str, str] = {
    "data/derived/terrain_imagery_buildings/": (
        "M13R geodata baked against the whole Bagmati-province boundary (20,297.8 km2), "
        "not the pinned valley; replaced by data/derived/s4_geodata (DECISIONS ADR S4)"
    ),
}

# Patterns to exclude from counted corpus (auxiliary/temporary files)
EXCLUDE_PATTERNS = {
    "*.smoke_stderr.log",
    "*.smoke_stdout.log",
    ".smoke_stderr.log",
    ".smoke_stdout.log",
}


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
    packaged_copy: bool = False
    label: str = "derived"


@dataclass
class Report:
    root: Path
    rows: list[FileRow] = field(default_factory=list)
    counted_bytes: int = 0
    total_bytes_all: int = 0
    duplicate_files: int = 0  # unexpected duplicates only
    packaged_files: int = 0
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

    def by_label(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {label: {"bytes": 0, "files": 0} for label in LABELS}
        for row in self.rows:
            if row.duplicate_of:
                continue
            out[row.label]["bytes"] += row.bytes
            out[row.label]["files"] += 1
        return out


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_provenance(repo_root: Path) -> dict:
    path = repo_root / "data" / "provenance.json"
    if not path.is_file():
        return {"defaults_by_root": {}, "defaults_by_prefix": {}, "files": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _provenance_for(rel: str, root_rel: str, provenance: dict) -> dict:
    """Root default, then every matching prefix default (shorter first), then the per-file row."""
    row: dict = {}
    root_default = (provenance.get("defaults_by_root") or {}).get(root_rel) or {}
    row.update({k: v for k, v in root_default.items() if not isinstance(v, dict)})
    prefixes = provenance.get("defaults_by_prefix") or {}
    for prefix in sorted((p for p in prefixes if rel.startswith(p)), key=len):
        row.update(prefixes[prefix])
    row.update((provenance.get("files") or {}).get(rel) or {})
    return row


def _sibling_manifest_is_synthetic(path: Path, cache: dict[Path, bool]) -> bool:
    """True when a *manifest*.json next to ``path`` declares synthetic placeholder output."""
    folder = path.parent
    if folder not in cache:
        synthetic = False
        for manifest in folder.glob("*manifest*.json"):
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            text = f"{data.get('source', '')} {data.get('data_kind', '')}".lower() if isinstance(data, dict) else ""
            if "synthetic-placeholder" in text or text.startswith("synthetic"):
                synthetic = True
        cache[folder] = synthetic
    return cache[folder]


def classify(rel: str, name: str, root_rel: str, provenance_row: dict, sibling_synthetic: bool) -> str:
    """Data label for one counted file (see module docstring for the rule order)."""
    source = str(provenance_row.get("source", "") or "").lower()
    if ".ktdt_cache" in rel or "cache" in name.lower():
        return "cache"
    if "_synthetic" in name.lower() or "synthetic-placeholder" in source or sibling_synthetic:
        return "synthetic"
    if any(rel.startswith(prefix) for prefix in SUPERSEDED_PREFIXES):
        return "superseded"
    explicit = provenance_row.get("label")
    if explicit:
        if explicit not in LABELS:
            raise ValueError(f"{rel}: unknown label {explicit!r} in data/provenance.json")
        return str(explicit)
    return ROOT_LABELS.get(root_rel, "derived")


def _packaged_copy(rel: str, original: str) -> bool:
    """Called only for identical SHA-256s. Match the Unity player layout exactly."""
    assets = "builds/Valley/Kathmandu_Data/StreamingAssets/"
    if rel.startswith(assets):
        return original == "unity/KTDT/Assets/StreamingAssets/" + rel.removeprefix(assets)

    mono = "builds/Valley/MonoBleedingEdge/etc/mono/"
    if not rel.startswith(mono) or not original.startswith(mono):
        return False
    version, _, name = rel.removeprefix(mono).partition("/")
    other, _, source = original.removeprefix(mono).partition("/")
    profiles = {"2.0", "4.0", "4.5"}
    return (
        version != other and {version, other} <= profiles
        and name == source
        and name in {"Browsers/Compat.browser", "DefaultWsdlHelpGenerator.aspx", "settings.map"}
    )


def collect(repo_root: Path, target_gb: float = 56.0) -> Report:
    provenance = load_provenance(repo_root)
    report = Report(root=repo_root, target_gb=target_gb, run_date=date.today().isoformat())
    seen_sha: dict[str, str] = {}
    sibling_cache: dict[Path, bool] = {}
    for root_rel, (category, _budget) in COUNTED_ROOTS.items():
        root_dir = repo_root / root_rel
        if not root_dir.is_dir():
            continue
        for path in sorted(root_dir.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(repo_root).as_posix()
            if any(Path(rel).match(pat) for pat in EXCLUDE_PATTERNS):
                continue
            size = path.stat().st_size
            sha = sha256_of(path)
            row_prov = _provenance_for(rel, root_rel, provenance)
            row = FileRow(
                path=rel,
                sha256=sha,
                bytes=size,
                category=category,
                source=str(row_prov.get("source", "") or ""),
                licence=str(row_prov.get("licence", "") or ""),
                command=str(row_prov.get("command", "") or ""),
                label=classify(rel, path.name, root_rel, row_prov,
                               _sibling_manifest_is_synthetic(path, sibling_cache)),
            )
            if sha in seen_sha:
                row.duplicate_of = seen_sha[sha]
                row.packaged_copy = _packaged_copy(rel, row.duplicate_of)
                if row.packaged_copy:
                    report.packaged_files += 1
                else:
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
    labels = report.by_label()
    lines = [
        "# Data inventory (counted roots)",
        "",
        f"- Generated: {report.run_date} by `python scripts/storage_report.py`",
        f"- **Counted: {report.counted_bytes} B ({report.counted_bytes / GB:.3f} GB)** "
        f"in {len(report.rows) - report.duplicate_files - report.packaged_files} unique files "
        f"({report.duplicate_files} unexpected duplicates, {report.packaged_files} packaged copies)",
        "- Packaged copies match the source SHA-256 and relative asset path in the Unity player "
        "or a shared Mono profile file. All copies remain in the manifest and gross bytes.",
        f"- Provenance coverage: {report.provenance_pct:.1f}% "
        f"({report.provenance_ok}/{len(report.rows)} rows with source+licence)",
        f"- Gross bytes under counted roots (before dedupe): {report.total_bytes_all} B",
        "- The 50-60 GB storage target is retired (DECISIONS ADR S2); size is not a goal.",
        "",
        "## Data labels",
        "",
        "Only `observed` and `derived` files may support a real-world claim; `simulated` files",
        "are model outputs on synthetic demand, and `synthetic`/`superseded` files support nothing.",
        "",
        "| Label | Bytes | GB | Files | Meaning |",
        "|---|---|---|---|---|",
    ]
    for label, meaning in LABELS.items():
        entry = labels[label]
        lines.append(f"| {label} | {entry['bytes']} | {entry['bytes'] / GB:.3f} | {entry['files']} | {meaning} |")
    lines += [
        "",
        "Superseded prefixes:",
        "",
    ]
    lines += [f"- `{prefix}`: {reason}" for prefix, reason in SUPERSEDED_PREFIXES.items()]
    lines += [
        "",
        "## Per-category breakdown",
        "",
        "| Category | Bytes | GB | Files |",
        "|---|---|---|---|",
    ]
    for _root, (label, _budget) in COUNTED_ROOTS.items():
        entry = cats.get(label, {"bytes": 0, "files": 0})
        lines.append(f"| {label} | {entry['bytes']} | {entry['bytes'] / GB:.3f} | {entry['files']} |")
    lines += [
        "",
        "Manifest: `data/MANIFEST.sha256` (path, SHA-256, bytes, category, label, "
        "source, licence, producing command). Legacy `data/generated/` "
        "(M0–M9 outputs) is outside the counted roots and not counted here.",
        "",
    ]
    return "\n".join(lines)


def render_manifest(report: Report) -> str:
    lines = [
        "# KTDT counted-corpus manifest",
        "# columns: sha256<TAB>bytes<TAB>path<TAB>category<TAB>label<TAB>source<TAB>licence<TAB>command<TAB>date",
        f"# generated {report.run_date} by scripts/storage_report.py; counted_bytes={report.counted_bytes}",
    ]
    for row in report.rows:
        dup = f" duplicate_of={row.duplicate_of}" if row.duplicate_of else ""
        if row.packaged_copy:
            dup = f" packaged_copy_of={row.duplicate_of}"
        lines.append("\t".join([
            row.sha256, str(row.bytes), row.path, row.category, row.label,
            row.source, row.licence, row.command + dup, report.run_date,
        ]))
    return "\n".join(lines) + ("\n" if len(lines) > 3 else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--target-gb", type=float, default=56.0,
                        help="ignored; kept for callers (storage target retired, DECISIONS ADR S2)")
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--check", action="store_true",
                        help="exit 1 if provenance < 100%% or unexpected duplicates exist")
    args = parser.parse_args(argv)
    repo_root = Path(args.root).resolve()
    report = collect(repo_root, target_gb=args.target_gb)
    manifest_path = Path(args.manifest) if args.manifest else repo_root / "data" / "MANIFEST.sha256"
    report_path = Path(args.report) if args.report else repo_root / "docs" / "STORAGE_REPORT.md"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(render_manifest(report), encoding="utf-8")
    report_path.write_text(render_markdown(report), encoding="utf-8")
    label_summary = ", ".join(f"{k}={v['files']}" for k, v in report.by_label().items() if v["files"])
    print(
        f"counted={report.counted_bytes} B ({report.counted_bytes / GB:.3f} GB) "
        f"files={len(report.rows)} dup={report.duplicate_files} packaged={report.packaged_files} "
        f"provenance={report.provenance_pct:.1f}% labels: {label_summary}"
    )
    print(f"manifest: {manifest_path}")
    print(f"report: {report_path}")
    if args.check:
        problems = []
        if report.provenance_pct < 100.0:
            problems.append(f"provenance {report.provenance_pct:.1f}% < 100%")
        if report.duplicate_files:
            problems.append(f"{report.duplicate_files} unexpected duplicate file(s)")
        if problems:
            print("CHECK FAIL: " + "; ".join(problems))
            return 1
        print("CHECK PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
