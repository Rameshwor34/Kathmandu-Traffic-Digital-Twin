"""Extract the Pulchowk overhead crossing and four stair approaches from the regional PBF."""
from hashlib import file_digest
import json
from pathlib import Path
import osmium
from pyproj import Transformer
from core120_crosswalks import PBF

WAYS = (120443300, 120443303, 120443305)
TARGET = Path(__file__).resolve().parents[1]/"research/results/explorer/arcs/bridge.json"


def main():
    source = osmium.FileProcessor(PBF).with_locations().with_filter(
        osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.IdFilter(WAYS))
    proj = Transformer.from_crs(4326, 32645, always_xy=True)
    entries = {}
    for w in source:
        if w.id not in WAYS:
            continue
        if w.id == WAYS[0]:
            if w.tags.get("bridge") != "yes" or w.tags.get("highway") != "footway" or len(w.nodes) != 2:
                raise ValueError("Check revised bridge outline")
        elif w.tags.get("highway") != "steps" or len(w.nodes) != 3:
            raise ValueError("Check revised stair outline")
        points = []
        for node in w.nodes:
            e, n = proj.transform(node.lon, node.lat)
            points.append(dict(node=node.ref, east=round(e, 3), north=round(n, 3)))
        entries[w.id] = dict(way=w.id, kind=w.tags["highway"], points=points)
    ways = [entries[key] for key in WAYS]
    if [x["points"][1] for x in ways[1:]] != ways[0]["points"]:
        raise ValueError("Stairs must join the deck ends")
    with PBF.open("rb") as fh:
        digest = file_digest(fh, "sha256").hexdigest()
    result = dict(credit="© OpenStreetMap contributors, ODbL 1.0", source_sha256=digest, epsg=32645, ways=ways)
    TARGET.write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
    print(TARGET)


if __name__ == "__main__":
    main()
