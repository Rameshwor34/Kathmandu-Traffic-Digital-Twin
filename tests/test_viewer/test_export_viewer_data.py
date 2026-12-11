"""Tests for scripts/export_viewer_data.py on a synthetic mini net."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

NET_XML = """<?xml version="1.0" encoding="UTF-8"?>
<net version="1.20" lefthand="true">
  <location netOffset="-330000.00,-3060000.00" convBoundary="0.00,0.00,1000.00,1000.00"
            origBoundary="85.29,27.70,85.30,27.71"
            projParameter="+proj=utm +zone=45 +ellps=WGS84 +datum=WGS84 +units=m +no_defs"/>
  <edge id="e1" from="j1" to="j2" priority="3" type="highway.residential"
        shape="100.00,100.00 500.00,100.00 900.00,100.00">
    <lane id="e1_0" index="0" speed="13.89" length="800.00" shape="100.00,100.00 900.00,100.00"/>
  </edge>
  <edge id=":internal0" function="internal" type="highway.residential" shape="0.00,0.00 10.00,10.00">
    <lane id=":internal0_0" index="0" speed="5.00" length="10.00" shape="0.00,0.00 10.00,10.00"/>
  </edge>
  <junction id="j1" type="priority" x="100.00" y="100.00"/>
  <junction id="j2" type="traffic_light" x="900.00" y="100.00"/>
</net>
"""

FRAMES = [
    {"protocol": "traffic-twin-frame", "version": 0, "t": 5.0, "vehicles": []},
    {"protocol": "traffic-twin-frame", "version": 0, "t": 10.0, "vehicles": [
        {"id": "veh_0001", "type": "motorcycle", "edge": "e1", "lane": 0,
         "x": 500.0, "y": 100.0, "speed": 5.5, "angle": 90.0}]},
]


def _load_module():
    script = Path(__file__).resolve().parents[2] / "scripts" / "export_viewer_data.py"
    spec = importlib.util.spec_from_file_location("export_viewer_data", script)
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_viewer_data"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def mini_inputs(tmp_path):
    net = tmp_path / "mini.net.xml"
    net.write_text(NET_XML, encoding="utf-8")
    frames = tmp_path / "frames.jsonl"
    frames.write_text("\n".join(json.dumps(f) for f in FRAMES) + "\n", encoding="utf-8")
    return net, frames, tmp_path / "scene.json"


def test_export_converts_coords_and_skips_internal_edges(mini_inputs):
    module = _load_module()
    net, frames, out = mini_inputs
    scene = module.export_viewer_data(net_path=net, frames_path=frames, out_path=out)
    on_disk = json.loads(out.read_text(encoding="utf-8"))
    assert on_disk == scene

    assert [r["id"] for r in scene["roads"]] == ["e1"]  # internal edge excluded
    assert scene["roads"][0]["lanes"] == 1
    # origin = convBoundary centre (500,500) - netOffset -> EPSG (330500, 3060500)
    assert scene["meta"]["origin_easting_m"] == 330500.0
    assert scene["meta"]["origin_northing_m"] == 3060500.0
    assert scene["meta"]["crs"] == "EPSG:32645"
    # first road point (100,100) net -> EPSG (330100, 3060100) -> rel (-400,-400)
    assert scene["roads"][0]["points"][0] == [-400.0, -400.0]
    # traffic_light junction only
    assert scene["signals"] == [[400.0, -400.0]]
    # vehicle (500,100) net -> rel (0,-400)
    vehicle = scene["frames"][1]["v"][0]
    assert vehicle == ["veh_0001", "motorcycle", 0.0, -400.0, 5.5, 90.0]
    assert scene["frames"][0]["t"] == 5.0


def test_export_missing_netoffset_raises(tmp_path):
    module = _load_module()
    net = tmp_path / "bad.net.xml"
    net.write_text('<net><location convBoundary="0,0,1,1"/></net>', encoding="utf-8")
    frames = tmp_path / "frames.jsonl"
    frames.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="netOffset"):
        module.build_scene(net_path=net, frames_path=frames)
