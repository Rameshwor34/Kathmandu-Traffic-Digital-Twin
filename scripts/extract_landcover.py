"""Cache agricultural and vegetated OSM areas intersecting the valley neighbourhood."""
from collections import Counter
import json
import osmium
from extract_regional_buildings import CACHE, source_pbf

CLASSES = {"farmland": 1, "orchard": 2, "vineyard": 2, "plant_nursery": 2,
           "meadow": 3, "grass": 3, "grassland": 3, "recreation_ground": 3,
           "forest": 4, "wood": 4, "scrub": 4, "farmyard": 5, "construction": 5,
           "greenhouse_horticulture": 1, "allotments": 1, "park": 3}


def main():
    path = CACHE / "landcover.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    pbf = source_pbf()
    keys = ("landuse", "natural", "leisure")
    processor = (osmium.FileProcessor(str(pbf)).with_locations("sparse_file_array")
                 .with_areas(osmium.filter.KeyFilter(*keys))
                 .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
                 .with_filter(osmium.filter.KeyFilter(*keys)))
    factory = osmium.geom.WKBFactory()
    counts = Counter()
    with path.with_suffix(".tmp").open("w") as output:
        for area in processor:
            kind = next((area.tags[k] for k in keys if area.tags.get(k) in CLASSES), None)
            if not kind:
                continue
            ring = next(iter(area.outer_rings()), None)
            if not ring:
                continue
            loc = ring[0].location
            if not loc.valid() or not (85.0 < loc.lon < 85.8 and 27.3 < loc.lat < 28):
                continue
            try:
                shape = factory.create_multipolygon(area)
            except (RuntimeError, ValueError):
                continue
            counts[kind] += 1
            print(json.dumps([area.id, kind, shape]), file=output)
    path.with_suffix(".tmp").replace(path)
    print(counts)


if __name__ == "__main__":
    main()
