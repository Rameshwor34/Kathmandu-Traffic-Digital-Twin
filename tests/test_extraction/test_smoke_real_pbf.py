"""M2-U1-C5 small real-extraction smoke test against the present Nepal PBF.

Marked ``requires_external_data``: skips cleanly when the checksum-pinned PBF
from assets/MANIFEST.csv is absent (e.g. the Documents copy / CI). This is a
readiness smoke test only - hash verification + node scan in a tiny bbox -
NOT the Valley extraction (that is M2-U2).
"""

from pathlib import Path

import pytest

from traffic_twin.extraction.dryrun import load_manifest, sha256_file

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "assets" / "MANIFEST.csv"

# Tiny bbox (~0.5 km) around Ratnapark, Kathmandu (lon, lat centre).
BBOX = (85.317, 27.712, 85.327, 27.722)  # min_lon, min_lat, max_lon, max_lat


def _pbf_path() -> Path | None:
    if not MANIFEST_PATH.is_file():
        return None
    manifest = load_manifest(MANIFEST_PATH)
    row = manifest.get("osm_nepal_pbf")
    if not row:
        return None
    candidate = REPO_ROOT / row["relative_path"]
    return candidate if candidate.is_file() else None


PBF = _pbf_path()


@pytest.mark.requires_external_data
@pytest.mark.skipif(PBF is None, reason="Nepal PBF not present in this checkout (see assets/MANIFEST.csv)")
def test_real_pbf_hash_and_bbox_node_scan():
    import osmium

    manifest = load_manifest(MANIFEST_PATH)
    row = manifest["osm_nepal_pbf"]
    assert PBF.stat().st_size == int(row["size_bytes"])
    assert sha256_file(PBF) == row["sha256"]

    min_lon, min_lat, max_lon, max_lat = BBOX
    count = 0

    class BBoxCounter(osmium.SimpleHandler):
        def node(self, node):
            if min_lon <= node.location.lon <= max_lon and min_lat <= node.location.lat <= max_lat:
                nonlocal count
                count += 1

    reader = osmium.io.Reader(str(PBF))
    try:
        osmium.apply(reader, BBoxCounter())  # osmium 4.x: apply(reader, handler)
    finally:
        reader.close()
    assert count > 0
