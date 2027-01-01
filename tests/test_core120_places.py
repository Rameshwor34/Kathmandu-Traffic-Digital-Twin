"""Projection, labels, masks and the optional local gazetteer."""
import json
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import core120_places as places


def test_north_up_pixel_transform():
    p = places
    assert p.pixel(p.WEST-p.X0, p.NORTH-p.Z0) == (0, 0)
    assert p.pixel(p.EAST-p.X0, p.SOUTH-p.Z0) == p.PIXELS
    assert p.pixel(0, 0) == pytest.approx((5823.94/8, 3331.71/8))
    assert p.pixel(8, -8) == pytest.approx(np.array(p.pixel(0, 0)) + 1)


def test_source_raster_orientation(tmp_path):
    f = tmp_path/"mask.bin"
    with f.open("wb") as stream:
        stream.truncate(7296*8064)
        # The south-up source has 2976 full rows below the selection.
        stream.seek(2976*8064+1728)
        stream.write(bytes([22]))
        stream.seek(4991*8064+1728+2399)
        stream.write(bytes([45]))
    mask = places.region_crop(f)
    assert mask.shape == (2016, 2400)
    assert mask[-1, 0] == 22
    assert mask[0, -1] == 45


def test_unicode_names_and_display_filters():
    assert places.names({"name": "रानी पोखरी", "name:en": "Rani   Pokhari"}) == ("Rani Pokhari", "रानी पोखरी")
    assert places.names({"name:en": "<b>market</b>", "name": "Square"}) == ("Square", "")
    assert places.names({"name:en": "123", "name": "123"}) == ("", "")
    assert places.names({"name:en": "Bad\nname", "name:ne": "पाटन"}) == ("", "पाटन")


def test_curated_osm_ids_unique():
    keys = [entry[0] for entry in places.FEATURED]
    for _, group in places.GROUPS:
        keys += group.split()
    assert len(keys) == len(set(keys)) >= 45
    assert all(re.fullmatch(r"[wn]\d+", key) for key in keys)


def test_street_choice_is_a_single_way(monkeypatch):
    monkeypatch.setattr(places, "FEATURED", [("w56688296","Stupa",150,"Boudhanath","Boudha")])
    monkeypatch.setattr(places, "GROUPS", [])
    rows = [
        ["way", 56688296, {"name": "Stupa"}, 1, 2, 0],
        ["way", 1, {"name": "Map Street"}, 3, 4, 10],
        ["way", 2, {"name": "Map street"}, 6, 7, 20],
        ["way", 3, {"name": "Absent Road"}, 8, 9, 60],
        ["node", 4, {"name": "Node"}, 10, 11, 0],
    ]
    result = places.lookup(rows, {1, 2, 4})
    assert len(result) == 2
    assert result[1]["osm"] == "way/2"
    assert (result[1]["x"], result[1]["z"]) == (6, 7)


@pytest.mark.skipif(not (places.OUT/"places.json").exists(), reason="Local OSM export not installed")
def test_local_bundle():
    d = json.loads((places.OUT/"places.json").read_text(encoding="utf8"))
    assert d["epsg"] == 32645
    assert d["bounds"] == [328665, 3059895, 340665, 3069975]
    path = places.OUT/"map.png"
    assert d["map_sha256"] == places.digest(path)
    with Image.open(path) as image:
        assert image.size == places.PIXELS
        image.verify()
    rows = d["places"]
    destinations = [e for e in rows if e["category"] != "Street"]
    streets = [e for e in rows if e["category"] == "Street"]
    assert len(destinations) == 78
    assert len(streets) == len({e["name"].casefold() for e in streets}) == 1948
    assert destinations + streets == rows
    assert destinations[0]["name"] == "Boudhanath"
    assert destinations[0]["ne"] == "बौद्धनाथ स्तूप"
    assert sum(bool(e["ne"]) for e in rows) == 545
    for row in rows:
        assert re.fullmatch(r"(node|way)/\d+", row["osm"])
        assert row["name"].isascii() and row["name"].isprintable()
        x, y = places.pixel(row["x"], row["z"])
        assert 0 <= x < 1500 and 0 < y <= 1260
        assert 100 <= row["distance"] <= 700
