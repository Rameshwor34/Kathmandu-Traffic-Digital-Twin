"""Structural checks for assets/MANIFEST.csv (S4, audit finding A4).

Every row must have exactly the header's columns (fields containing commas
must be quoted), asset ids must be unique, and any asset whose id marks it as
synthetic must say "synthetic" in its source field, so synthetic data can
never be mistaken for observed data.
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "assets" / "MANIFEST.csv"
EXPECTED_HEADER = [
    "asset_id",
    "relative_path",
    "size_bytes",
    "sha256",
    "source_url",
    "licence",
    "redistribution_allowed",
    "acquired_date",
    "used_by_milestone",
]


def _rows() -> list[list[str]]:
    with MANIFEST.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


def test_header_is_expected() -> None:
    assert _rows()[0] == EXPECTED_HEADER


def test_every_row_has_header_width() -> None:
    bad = [(i + 1, row[0], len(row)) for i, row in enumerate(_rows()) if len(row) != len(EXPECTED_HEADER)]
    assert not bad, f"rows with wrong field count (quote fields containing commas): {bad}"


def test_asset_ids_unique() -> None:
    ids = [row[0] for row in _rows()[1:]]
    assert len(ids) == len(set(ids))


def test_synthetic_assets_are_labelled_in_source() -> None:
    header, *body = _rows()
    source = header.index("source_url")
    for row in body:
        if "synthetic" in row[0]:
            assert row[source].lower().startswith("synthetic"), row[0]


def test_sha256_and_size_are_well_formed() -> None:
    header, *body = _rows()
    for row in body:
        record = dict(zip(header, row))
        assert record["size_bytes"].isdigit(), record["asset_id"]
        digest = record["sha256"]
        assert len(digest) == 64 and all(c in "0123456789abcdef" for c in digest), record["asset_id"]


def test_nepal_snapshot_matches_registry_and_extractor():
    import yaml

    registry = yaml.safe_load((ROOT / "data/registry.yaml").read_text(encoding="utf-8"))
    pin = next(r for r in registry["datasets"] if r["id"] == "osm_nepal_pbf")
    with MANIFEST.open(encoding="utf-8", newline="") as stream:
        asset = next(r for r in csv.DictReader(stream) if r["asset_id"] == pin["id"])
    assert asset["source_url"] == pin["url"] == "https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf"
    assert asset["relative_path"] == pin["path"]
    assert int(asset["size_bytes"]) == pin["size_bytes"]
    assert asset["sha256"] == pin["sha256"]
