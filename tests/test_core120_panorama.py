"""Use public metadata and synthetic bytes, never require external services or a JPEG cache."""
from io import BytesIO
from pathlib import Path
import sys
import pytest

Image = pytest.importorskip("PIL.Image")
pytest.importorskip("pyproj")
pytest.importorskip("requests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import core120_panorama as photos


def feature():
    p = photos.stops()[0]
    return dict(id=p["id"], collection=p["url"].split("/")[-3],
                geometry=dict(coordinates=[p["lon"], p["lat"]]),
                assets={"hd": {"href": p["asset"]}}, properties={
                    "license": "CC-BY-SA-4.0", "geovisio:visibility": "anyone",
                    "geovisio:status": "ready", "pers:interior_orientation": {"field_of_view": 360},
                    "geovisio:producer": p["author"], "datetime": p["date"], "view:azimuth": p["heading"]})


def test_pinned_alignment():
    items = photos.stops()
    assert len(items) == 10
    assert [x["id"][:8] for x in items if x["shift_m"]] == ["ff426666"]
    assert items[4]["shift_m"] == pytest.approx(1.645, abs=.001)
    assert items[4]["roof_depth_m"] == 1.142
    assert [x["road_gap_m"] for x in items if x["road_gap_m"]] == [2.521]
    assert all((p["width"], p["height"]) == (3072, 1536) for p in items)
    assert photos.record(feature()).items() <= items[0].items()


@pytest.mark.parametrize("key,value", [
    ("geovisio:status", "pending"), ("geovisio:visibility", "private"), ("license", "unknown"),
    ("view:azimuth", float("nan")), ("geovisio:producer", ""), ("pers:interior_orientation", {"field_of_view": 85})])
def test_reject_unsuitable_sources(key, value):
    f = feature()
    f["properties"][key] = value
    with pytest.raises(ValueError):
        photos.record(f)


def test_reject_wrong_location_and_asset():
    f = feature()
    f["geometry"]["coordinates"] = [85, 25]
    with pytest.raises(ValueError, match="Outside"):
        photos.record(f)
    f = feature()
    f["assets"]["hd"]["href"] += "?redirect=1"
    with pytest.raises(ValueError, match="source"):
        photos.record(f)


def test_deck_geometry_and_azimuth():
    import json
    from math import atan2, degrees, hypot
    ways = json.loads((photos.RESULTS/"bridge.json").read_text(encoding="utf8"))["ways"]
    deck = ways[0]["points"]
    assert [x["points"][1] for x in ways[1:]] == deck
    assert hypot(*(deck[1][k]-deck[0][k] for k in ("east","north"))) == pytest.approx(23.484, abs=.001)
    centre = [(deck[0][k]+deck[1][k])/2 for k in ("east", "north")]
    for i, stop in enumerate(photos.stops()):
        if i < 7:
            assert not stop["bridge_reference"] and stop["model_heading"] == stop["heading"]
            continue
        assert stop["bridge_reference"] and stop["heading"] == 0
        target = degrees(atan2(centre[0]-stop["east"], centre[1]-stop["north"]))
        offset = (target-stop["model_heading"]+180) % 360
        col = offset/360*stop["width"]
        error = abs(col-photos.DECK_COLUMNS[stop["id"][:8]])
        assert min(error, stop["width"]-error) < .05


def test_verify_content():
    for shape, fmt in [((8, 8), "JPEG"), ((16, 8), "PNG"), ((16, 8), "JPEG")]:
        output = BytesIO()
        Image.new("RGB", shape).save(output, format=fmt)
        if fmt == "JPEG" and shape == (16, 8):
            assert photos.validate(output.getvalue()) == shape
        else:
            with pytest.raises(ValueError):
                photos.validate(output.getvalue())
        with pytest.raises(ValueError, match="Changed"):
            photos.checked(photos.stops()[0], output.getvalue())
