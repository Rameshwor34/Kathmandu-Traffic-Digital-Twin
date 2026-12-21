"""Cache OSM building areas around the explorer, including multipolygon relations."""
import csv
import hashlib
import json
from pathlib import Path

import osmium

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/explorer"


def source_pbf():
    with (ROOT/"assets/MANIFEST.csv").open(encoding="utf-8-sig") as src:
        row = next(r for r in csv.reader(src) if r[0] == "osm_nepal_pbf")
    pbf = ROOT / row[1]
    with pbf.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != row[3]:
            raise ValueError("unexpected Nepal PBF")
    return pbf


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    pbf = source_pbf()
    processor = (osmium.FileProcessor(str(pbf)).with_locations("sparse_file_array")
                 .with_areas(osmium.filter.KeyFilter("building"))
                 .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
                 .with_filter(osmium.filter.KeyFilter("building")))
    factory = osmium.geom.WKBFactory()
    tmp = CACHE/"areas.tmp"
    kept = errors = 0
    with tmp.open("w", encoding="utf8") as output:
        for i, area in enumerate(processor):
            if i % 500000 == 0:
                print(i, kept, errors)
            ring = next(iter(area.outer_rings()), None)
            if not ring:
                continue
            loc = ring[0].location
            if not loc.valid() or not (85.10 < loc.lon < 85.65 and 27.42 < loc.lat < 27.90):
                continue
            if area.tags.get("building") == "no":
                continue
            try:
                shape = factory.create_multipolygon(area)
            except (RuntimeError, ValueError):
                errors += 1
                continue
            tags = [area.tags.get(k) for k in ("building", "height", "building:levels")]
            print(json.dumps([area.id, *tags, shape]), file=output)
            kept += 1
    print("Cached", kept, "geometry errors", errors)
    tmp.replace(CACHE/"areas.jsonl")


if __name__ == "__main__":
    main()
