"""Storage integrity tests: provenance, duplicates, orphans and data labels.

Every file under a counted root must have a manifest row with non-empty
source+licence (100% provenance), no two counted files may share a
SHA-256 (duplicates never count twice), the rendered report totals
must match the collected rows, and every file must carry a data label
(observed / derived / simulated / synthetic / superseded / project / cache)
so synthetic or superseded data can never be reported as observed (S4, A4).
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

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
    assert "Gold band" not in markdown
    for row in report.rows:
        assert row.label in storage.LABELS
        assert row.path in manifest
        assert row.sha256 in manifest
    labels = report.by_label()
    assert sum(v["files"] for v in labels.values()) == len(report.rows) - report.duplicate_files


def test_real_corpus_labels_are_honest():
    storage = _load_storage()
    report = storage.collect(REPO)
    for row in report.rows:
        name = Path(row.path).name.lower()
        if "_synthetic" in name:
            assert row.label == "synthetic", row.path
        if row.path.startswith(("data/sim_out/", "data/scenarios/")):
            assert row.label == "simulated", row.path
        if row.path.startswith("data/derived/terrain_imagery_buildings/") and "_synthetic" not in name:
            assert row.label == "superseded", row.path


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


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def test_labels_follow_the_documented_rules(tmp_path):
    storage = _load_storage()
    root = tmp_path / "repo"
    files = {
        "data/raw/osm/extract.pbf": b"raw",
        "data/derived/s4/dem.tif": b"dem",
        "data/derived/old/dem_utm_synthetic.tif": b"synthetic-by-name",
        "data/derived/fallback/out.tif": b"synthetic-by-manifest",
        "data/derived/terrain_imagery_buildings/dem/dem_utm.tif": b"superseded",
        "data/derived/explicit/model.bin": b"explicit-label",
        "data/sim_out/run1/tripinfo.xml": b"simulated",
        "unity/KTDT/Assets/Scripts/A.cs": b"project",
        "data/derived/s4/tile_cache.bin": b"cache",
    }
    for rel, content in files.items():
        _write(root / rel, content)
    (root / "data" / "derived" / "fallback" / "x_manifest.json").write_text(
        json.dumps({"source": "synthetic-placeholder"}), encoding="utf-8")
    provenance = {
        "defaults_by_root": {
            root_rel: {"source": f"src {root_rel}", "licence": "lic", "command": "cmd"}
            for root_rel in ("data/raw", "data/derived", "data/sim_out", "unity/KTDT/Assets")
        },
        "defaults_by_prefix": {
            "data/derived/s4/": {"source": "short prefix", "licence": "lic-s4"},
            "data/derived/s4/dem": {"source": "longest prefix wins"},
            "data/derived/explicit/": {"label": "observed"},
        },
        "files": {"data/raw/osm/extract.pbf": {"source": "per-file row wins"}},
    }
    (root / "data" / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")

    report = storage.collect(root)
    by_path = {row.path: row for row in report.rows}
    expected = {
        "data/raw/osm/extract.pbf": "observed",
        "data/derived/s4/dem.tif": "derived",
        "data/derived/old/dem_utm_synthetic.tif": "synthetic",
        "data/derived/fallback/out.tif": "synthetic",
        "data/derived/fallback/x_manifest.json": "synthetic",
        "data/derived/terrain_imagery_buildings/dem/dem_utm.tif": "superseded",
        "data/derived/explicit/model.bin": "observed",
        "data/sim_out/run1/tripinfo.xml": "simulated",
        "unity/KTDT/Assets/Scripts/A.cs": "project",
        "data/derived/s4/tile_cache.bin": "cache",
    }
    assert {path: by_path[path].label for path in expected} == expected
    assert by_path["data/derived/s4/dem.tif"].source == "longest prefix wins"
    assert by_path["data/derived/s4/dem.tif"].licence == "lic-s4"
    assert by_path["data/raw/osm/extract.pbf"].source == "per-file row wins"
    assert report.provenance_pct == 100.0

    markdown = storage.render_markdown(report)
    assert "| superseded | " in markdown and "| synthetic | " in markdown
    manifest_lines = [line.split("\t") for line in storage.render_manifest(report).splitlines()
                      if not line.startswith("#")]
    assert {line[2]: line[4] for line in manifest_lines}["data/sim_out/run1/tripinfo.xml"] == "simulated"


def test_unknown_explicit_label_is_rejected(tmp_path):
    storage = _load_storage()
    root = tmp_path / "repo"
    _write(root / "data" / "derived" / "a.bin", b"a")
    (root / "data" / "provenance.json").write_text(json.dumps({
        "defaults_by_root": {"data/derived": {"source": "s", "licence": "l", "label": "real"}},
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown label"):
        storage.collect(root)


def test_check_mode_no_longer_enforces_the_retired_size_target(tmp_path):
    storage = _load_storage()
    root = tmp_path / "repo"
    _write(root / "data" / "derived" / "a.bin", b"tiny")
    (root / "data" / "provenance.json").write_text(json.dumps({
        "defaults_by_root": {"data/derived": {"source": "s", "licence": "l"}},
    }), encoding="utf-8")
    rc = storage.main(["--root", str(root), "--manifest", str(tmp_path / "m.tsv"),
                       "--report", str(tmp_path / "r.md"), "--check"])
    assert rc == 0
