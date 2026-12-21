"""Read only architectural finish and roof tags from the pinned Nepal extract."""
import json

import osmium

from extract_regional_buildings import CACHE, source_pbf

TAGS = ("building:material", "roof:material", "roof:colour", "roof:shape",
        "roof:orientation", "roof:height")


def main():
    with (CACHE / "areas.jsonl").open(encoding="utf8") as stream:
        ids = {json.loads(line)[0] for line in stream}
    records = {}
    objects = osmium.FileProcessor(str(source_pbf()), osmium.osm.WAY | osmium.osm.RELATION)
    for obj in objects.with_filter(osmium.filter.KeyFilter("building")):
        # Osmium area IDs distinguish a way from a relation with the same numeric ID.
        key = obj.id * 2 + int(obj.is_relation())
        if key in ids:
            tags = {k: obj.tags[k] for k in TAGS if k in obj.tags}
            if tags:
                records[key] = tags
    path = CACHE / "finishes.json"
    path.with_suffix(".tmp").write_text(json.dumps(records), encoding="utf8")
    path.with_suffix(".tmp").replace(path)
    print(len(records), "tagged building areas")


if __name__ == "__main__":
    main()
