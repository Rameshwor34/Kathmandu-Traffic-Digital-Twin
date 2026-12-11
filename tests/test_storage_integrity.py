"""Storage integrity tests (directive v2 §5): provenance, duplicates, orphans.

Every file under a counted root must have a manifest row with non-empty
source+licence (100% provenance), no two counted files may share a
SHA-256 (duplicates never count twice), and the rendered report totals
must match the collected rows.
"""

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _load_storage():
    script = REPO / "scripts" / "storage_report.py"
    spec = importlib.util.spec_from_file_location("storage_report", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules["storage_report"] = module
    spec.loader.exec_module(module)
    return module


def test_counted_corpus_provenance_and_no_duplicates():
    storage = _load_storage()
    report = storage.collect(REPO)
    assert report.duplicate_files == 0, [
        f"{r.path} duplicates {r.duplicate_of}" for r in report.rows if r.duplicate_of
    ]
    assert report.provenance_pct == 100.0, [
        f"{r.path}: source={r.source!r} licence={r.licence!r}"
        for r in report.rows
        if not (r.source and r.licence)
    ]
    # counted bytes = sum of unique rows
    assert report.counted_bytes == sum(
        r.bytes for r in report.rows if not r.duplicate_of
    )


def test_report_rendering_matches_collection():
    storage = _load_storage()
    report = storage.collect(REPO)
    markdown = storage.render_markdown(report)
    manifest = storage.render_manifest(report)
    assert f"{report.counted_bytes} B" in markdown
    for row in report.rows:
        assert row.path in manifest
        assert row.sha256 in manifest


def test_no_orphan_counted_files_on_disk(tmp_path):
    storage = _load_storage()
    # Build a synthetic counted tree: a file without provenance must
    # surface as a provenance failure (orphan), a duplicate must surface.
    root = tmp_path / "repo"
    (root / "data" / "raw").mkdir(parents=True)
    (root / "data" / "provenance.json").write_text(
        '{"defaults_by_root": {}, "files": {}}', encoding="utf-8"
    )
    file_a = root / "data" / "raw" / "a.bin"
    file_b = root / "data" / "raw" / "b.bin"
    file_a.write_bytes(b"same-content")
    file_b.write_bytes(b"same-content")
    report = storage.collect(root)
    assert report.duplicate_files == 1
    assert report.provenance_pct == 0.0
    assert report.counted_bytes == len(b"same-content")  # deduped
