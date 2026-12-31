"""Local projection, identity and surface tests without starting a traffic simulator."""
import json
from pathlib import Path
import struct
import sys

import numpy as np
import pytest
import shapely as shp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import core120_lanes as lanes


def pair():
    common = dict(time=181, queues=[1], states=["r"])
    raw = dict(**common, vehicles=[[2, 7600.0004, 13370.0, 45.0, 3.0, "car"]])
    core = dict(**common, vehicles=[dict(id=2, x=0., z=0., angle=45., speed=3., kind="car")])
    return raw, core, np.array([-326888.94, -3053273.29])


def test_network_projection():
    indices, points = lanes.check_frame(*pair())
    assert indices.tolist() == [0]
    np.testing.assert_allclose(points, [[.0004, 0]], atol=1e-8)
    assert lanes.crop(np.array([[328665, 3059895], [340665, 3059895], [328665, 3069975]])).tolist() == [True, False, False]


@pytest.mark.parametrize("key,value", [("id", 3), ("angle", 4), ("x", 1), ("speed", 9), ("kind", "bus")])
def test_changed_pose(key, value):
    raw, core, offset = pair()
    core["vehicles"][0][key] = value
    with pytest.raises(ValueError):
        lanes.check_frame(raw, core, offset)


@pytest.mark.parametrize("key,value", [("queues", [3]), ("time", 182), ("states", ["g"]), ("vehicles", [])])
def test_changed_frame(key, value):
    raw, core, offset = pair()
    core[key] = value
    with pytest.raises(ValueError):
        lanes.check_frame(raw, core, offset)


def test_model_surface(tmp_path):
    name = tmp_path/"lanes.bin"
    lane = {"s": shp.LineString([(0, 0), (50, 0), (50, 50)])}
    triangles = lanes.lane_surface(lane, {"s": 3}, name)
    assert name.read_bytes()[:4] == b"KTL1"
    assert len(name.read_bytes()) == 8+8*struct.unpack_from("<i", name.read_bytes(), 4)[0]+len(triangles)*24
    assert np.max(np.linalg.norm(np.roll(triangles, -1, axis=1)-triangles, axis=2)) <= 10.001
    area = shp.union_all(shp.polygons(triangles))
    assert area.covers(shp.Point(25, 1.49))
    assert not area.covers(shp.Point(25, 1.51))
    with pytest.raises(ValueError):
        lanes.lane_surface(lane, {"s": 0}, name)


def test_published_distances():
    data = json.loads(lanes.RESULT.read_text())
    assert data["assigned_lane"]["max_m"] <= .001
    assert data["model_layer"]["gap"]["max_m"] == 0
    assert data["asphalt_gap"]["over_1m"] == sum(data["over_1m_by_class"].values())
    assert data["core"] == data["pose_rounding"]["n"] == data["assigned_lane"]["n"] == data["asphalt_gap"]["n"]
    if (lanes.OUT/"lanes.bin").exists():
        assert lanes.sha(lanes.OUT/"lanes.bin") == data["model_layer"]["sha256"]
