"""Check the five presentation-only footprint masks against the original bake."""
from functools import lru_cache
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import struct

import pytest

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ktdt_cache/core120"
SOURCE = (ROOT / "unity/KTDT-HDRP/Assets/Core120Heritage.cs").read_text(encoding="utf8")
# Tile, OSM area, tagged height, expected ring size, farthest vertex and next vertex.
SITES = {
    "BoudhaSite": (145, 113376590, 4, 20, 48.980, 49.534),
    "DharaharaSite": (260, 2826386542, 51, 19, 7.744, 14.594),
    "SwayambhuSite": (155, 402447414, 12, 25, 13.485, 15.694),
    "NorthShrine": (155, 230753246, 17, 19, 4.094, 4.881),
    "SouthShrine": (155, 511505742, 17, 19, 4.426, 4.952),
}


def masks():
    """Read concrete centres and thresholds instead of retyping them in the checks."""
    code = re.sub(r"\s+", "", SOURCE)
    rule = code.split("staticboolHeritageProxy", 1)[1].split("return", 1)[1].split(";", 1)[0]
    result = {}
    for tile, clause in re.findall(r"id==(\d+)&&(.*?)(?=\|\|id==|$)", rule):
        for name, a, b in re.findall(r"\(p-(\w+)\)\.sqrMagnitude<([\d.]+)f?\*([\d.]+)", clause):
            match = re.search(rf"{name}=new\(([-\d.]+)f,([-\d.]+)f\)", code)
            assert match and a == b and name not in result
            result[name] = (int(tile), tuple(map(float, match.groups())), float(a))
    return result


def test_masks_are_disjoint_and_in_the_expected_cells():
    gates = masks()
    assert set(gates) == set(SITES)
    for name, (tile, centre, r) in gates.items():
        x, z = centre
        assert tile == SITES[name][0] == int((x + 5823.94)//480 + 25*((3331.71-z)//480))
        assert 0 < SITES[name][4] < r < SITES[name][5]
        for other, (_, q, size) in gates.items():
            if name != other:
                assert math.dist(centre, q) > r + size


@lru_cache(maxsize=1)
def features():
    file = CACHE / "features.csv"
    report = json.loads((ROOT / "research/results/explorer/core120.json").read_text())
    with file.open("rb") as src:
        assert hashlib.file_digest(src, "sha256").hexdigest() == report["tiles"]["features_sha256"]
    ids = {str(area) for _, area, *_ in SITES.values()}
    with file.open(encoding="utf8", newline="") as src:
        rows = [row for row in csv.DictReader(src) if row["area_id"] in ids]
    assert len(rows) == len(ids)
    return {int(row["area_id"]): row for row in rows}


@lru_cache(maxsize=3)
def geometry(tile):
    manifest = json.loads((CACHE / "tiles.json").read_text())
    data = (CACHE / f"tiles/{tile}.bin").read_bytes()
    assert hashlib.sha256(data).hexdigest() == manifest["tiles"][str(tile)]
    pos = 0
    parts = ([], [])
    while pos < len(data):
        count = struct.unpack_from("<ii", data, pos)
        pos += 8
        for group, n in zip(parts, count, strict=True):
            assert n > 0 and pos + 32*n <= len(data)
            group.extend(struct.iter_unpack("<8f", data[pos:pos+32*n]))
            pos += 32*n
    return parts


def contains(ring, point):
    x, z = point
    return sum((b > z) != (d > z) and x < a + (c-a)*(z-b)/(d-b)
               for (a, b), (c, d) in zip(ring, ring[1:]+ring[:1], strict=True)) % 2 == 1


@pytest.mark.requires_external_data
@pytest.mark.skipif(not (CACHE / "tiles.json").exists(), reason="Local Kathmandu bake unavailable")
@pytest.mark.parametrize("name", SITES)
def test_mask_matches_one_original_footprint(name):
    tile, area, height, n, edge, neighbour = SITES[name]
    _, centre, radius = masks()[name]
    row = features()[area]
    assert int(row["tile"]) == tile and row["source"] == "osm_height"
    assert float(row["height_m"]) == height
    ring = []
    for kind, faces in enumerate(geometry(tile)):
        selected, distances, outside = [], [], []
        for face in faces:
            xy = [face[j:j+2] for j in range(0, 4+2*kind, 2)]
            dist = [math.dist(centre, point) for point in xy]
            # Unity filters on corner zero. The other corners must agree.
            assert all(d < radius for d in dist) or all(d >= radius for d in dist)
            if dist[0] < radius:
                selected.append(face)
                distances.extend(dist)
            else:
                outside.extend(dist)
        assert len(selected) == n-2*kind
        assert max(distances) == pytest.approx(edge, abs=.00051)
        assert min(outside) == pytest.approx(neighbour, abs=.00051)
        style = int(row["wall_code"]) + 8*kind*int(row["roof_code"])
        assert all(face[7] == style for face in selected)
        if kind == 0:
            ring = [face[:2] for face in selected]
            assert len(set(ring)) == n and [face[2:4] for face in selected] == ring[1:]+ring[:1]
            assert contains(ring, (float(row["east"])-334488.94, float(row["north"])-3066643.29))
            assert len({face[6] for face in selected}) == 1
            top = selected[0][6]
        else:
            assert {face[i:i+2] for face in selected for i in (0, 2, 4)} == set(ring)
            assert all(face[6] == top for face in selected)
    if name == "BoudhaSite":
        block = SOURCE.split("Vector2[] Plinth=", 1)[1].split("};", 1)[0]
        offsets = re.findall(r"new\(([-\d.]+)f,([-\d.]+)f\)", block)
        positions = [(centre[0]+float(x), centre[1]+float(z)) for x, z in offsets]
        assert len(positions) == n
        assert max(min(math.dist(p, q) for q in positions) for p in ring) < .002
    if name.endswith("Shrine"):
        datum = re.search(rf"new Vector3\({name}\.x,([-\d.]+)f,{name}\.y\)", SOURCE)
        assert datum and float(datum[1]) == pytest.approx(top-height, abs=.00051)
