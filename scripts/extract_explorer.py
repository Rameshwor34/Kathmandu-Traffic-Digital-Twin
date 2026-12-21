"""Extract road centrelines for the wider Unity view from the pinned Nepal PBF."""
import csv
import hashlib
import json
from pathlib import Path
import osmium

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".ktdt_cache/explorer"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with (ROOT / "assets/MANIFEST.csv").open(encoding="utf-8-sig") as src:
        row = next(r for r in csv.reader(src) if r[0] == "osm_nepal_pbf")
    pbf = ROOT / row[1]
    with pbf.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != row[3]:
            raise ValueError("unexpected Nepal PBF")
    source = (osmium.FileProcessor(pbf, osmium.osm.NODE | osmium.osm.WAY)
              .with_locations("sparse_file_array")
              .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
              .with_filter(osmium.filter.KeyFilter("highway")))
    tmp = OUT / "roads.tmp"
    with tmp.open("w") as stream:
        for way in source:
            if len(way.nodes) < 2 or way.tags.get("area") == "yes":
                continue
            n = way.nodes[0]
            if not n.location.valid() or not (85.10 < n.lon < 85.65 and 27.42 < n.lat < 27.90):
                continue
            if not all(node.location.valid() for node in way.nodes):
                continue
            tags = {key: way.tags[key] for key in ("highway", "lanes", "width", "sidewalk", "oneway", "surface")
                    if key in way.tags}
            print(json.dumps([way.id, tags, [(n.lon, n.lat) for n in way.nodes]]), file=stream)
    tmp.replace(OUT / "roads.jsonl")


if __name__ == "__main__":
    main()
