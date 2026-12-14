#!/usr/bin/env python
"""Write the pinned Kathmandu Valley study boundary (S3).

Selects the five valley local-level units from the Open Knowledge Nepal
``bagmati.geojson`` by (DISTRICT, GaPa_NaPa), unions them, measures the area
in EPSG:32645, and writes one deterministic single-feature GeoJSON to
``configs/boundaries/kathmandu_valley_5mun.geojson``.

Usage (PowerShell, repo root):
    .\\.venv\\Scripts\\python.exe scripts\\create_valley_boundary.py           # write
    .\\.venv\\Scripts\\python.exe scripts\\create_valley_boundary.py --check   # verify only

``--check`` exits non-zero unless the committed file's geometry equals a fresh
union of the source (symmetric difference below 1 m2) and its area matches.
It never writes. Earlier versions of this script wrote to
``data/derived/valley_network/boundary.geojson`` and estimated area as
``deg**2 * 111.32**2`` (~133.7 km2); both are retired.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from traffic_twin.valley_boundary import (  # noqa: E402
    AREA_TOLERANCE_KM2,
    EXPECTED_AREA_KM2,
    PINNED_RELATIVE_PATH,
    SOURCE_RELATIVE_PATH,
    SOURCE_SHA256,
    ValleyBoundaryError,
    area_km2_epsg32645,
    build_feature_collection,
    dumps_geojson,
    load_pinned,
    select_valley_union,
    sha256_file,
)

SYMMETRIC_DIFFERENCE_LIMIT_M2 = 1.0


def _regenerate(source: Path):
    actual_sha = sha256_file(source)
    if actual_sha != SOURCE_SHA256:
        raise ValleyBoundaryError(
            f"source checksum mismatch for {source}: expected {SOURCE_SHA256}, got {actual_sha}"
        )
    document = json.loads(source.read_text(encoding="utf-8"))
    return select_valley_union(document), actual_sha


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default=str(ROOT / SOURCE_RELATIVE_PATH))
    parser.add_argument("--output", default=str(ROOT / PINNED_RELATIVE_PATH))
    parser.add_argument("--check", action="store_true", help="verify the existing output; write nothing")
    args = parser.parse_args(argv)

    source = Path(args.source)
    output = Path(args.output)

    try:
        union, source_sha = _regenerate(source)
    except (OSError, ValleyBoundaryError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    area = area_km2_epsg32645(union)
    print(f"source      {source} (sha256 {source_sha})")
    print(f"union       {union.geom_type}, area {area:.6f} km2 in EPSG:32645")
    if abs(area - EXPECTED_AREA_KM2) > AREA_TOLERANCE_KM2:
        print(f"ERROR: area {area:.6f} outside {EXPECTED_AREA_KM2} +/- {AREA_TOLERANCE_KM2}", file=sys.stderr)
        return 3

    if args.check:
        try:
            pinned, properties = load_pinned(output)
        except (OSError, ValueError, KeyError) as exc:
            print(f"ERROR: cannot load {output}: {exc}", file=sys.stderr)
            return 4
        difference_m2 = area_km2_epsg32645(pinned.symmetric_difference(union)) * 1_000_000.0
        print(f"pinned      {output} (sha256 {sha256_file(output)})")
        print(f"sym. diff.  {difference_m2:.6f} m2 (limit {SYMMETRIC_DIFFERENCE_LIMIT_M2})")
        if difference_m2 >= SYMMETRIC_DIFFERENCE_LIMIT_M2:
            print("ERROR: pinned boundary differs from a fresh union of the source", file=sys.stderr)
            return 5
        if properties.get("area_km2_epsg32645") != round(area, 3):
            print("ERROR: pinned area_km2_epsg32645 property does not match", file=sys.stderr)
            return 6
        print("OK")
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    text = dumps_geojson(build_feature_collection(union, source_sha256=source_sha))
    output.write_bytes(text.encode("utf-8"))
    print(f"wrote       {output} ({output.stat().st_size} bytes, sha256 {sha256_file(output)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
