"""Storage integrity tests: provenance, duplicates, orphans and data labels.

Every file under a counted root must have a manifest row with non-empty
source+licence (100% provenance), each SHA-256 contributes once to totals,
and only verified player copies may repeat. The rendered report totals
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
        f"{r.path} duplicates {r.duplicate_of}" for r in report.rows if r.duplicate_of and not r.packaged_copy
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
    assert sum(v["files"] for v in labels.values()) == len({row.sha256 for row in report.rows})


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


def test_packaged_copies_require_matching_paths_and_content(tmp_path):
    storage = _load_storage()
    assets = "unity/KTDT/Assets/StreamingAssets/"
    player = "builds/Valley/Kathmandu_Data/StreamingAssets/"
    mono = "builds/Valley/MonoBleedingEdge/etc/mono/"
    for prefix in (assets, player):
        _write(tmp_path / prefix / "Valley/streets.bin", b"roads")
    for version in ("2.0", "4.0", "4.5"):
        _write(tmp_path / mono / version / "Browsers/Compat.browser", b"profile")
    report = storage.collect(tmp_path)
    assert report.packaged_files == 3
    assert report.duplicate_files == 0
    assert report.counted_bytes == len(b"roadsprofile")
    assert report.total_bytes_all == 2 * len(b"roads") + 3 * len(b"profile")
    assert report.provenance_pct == 0  # Packaging cannot supply missing provenance.
    assert storage.render_manifest(report).count("packaged_copy_of=") == 3

    _write(tmp_path / player / "Valley/streets.bin", b"changed")
    _write(tmp_path / player / "Valley/wrong.bin", b"roads")
    _write(tmp_path / mono / "4.5/other.browser", b"profile")
    _write(tmp_path / "builds/Valley/backup.bin", b"roads")
    report = storage.collect(tmp_path)
    assert report.packaged_files == 2
    assert report.duplicate_files == 3
    assert report.counted_bytes == len(b"roadsprofilechanged")


def test_inventory_runs_after_outputs_and_rechecks_new_duplicates(tmp_path, monkeypatch):
    from ktdt import build_all

    assert build_all.STAGES[-1][0] == "storage_report"
    monkeypatch.setattr(build_all, "CACHE_DIR", tmp_path / "cache")
    storage = _load_storage()
    _write(tmp_path / "data/raw/one", b"original")
    (tmp_path / "data/provenance.json").write_text(json.dumps({
        "defaults_by_root": {"data/raw": {"source": "fixture", "licence": "test"}}
    }), encoding="utf-8")
    original_main = storage.main
    monkeypatch.setattr(storage, "main", lambda args: original_main(["--root", str(tmp_path), *args]))
    monkeypatch.setattr(build_all, "_load_script", lambda name: storage)
    stage = ("storage_report", build_all.stage_storage_report, [], False)
    assert build_all.run_stage(*stage) == "ran"
    _write(tmp_path / "data/raw/two", b"original")
    with pytest.raises(RuntimeError, match="storage_report exited 1"):
        build_all.run_stage(*stage)
