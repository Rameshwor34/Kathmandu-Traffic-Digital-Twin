"""The browser page's link between the live traffic model and Unity (viewer/unity/traffic.mjs)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
import {readFileSync} from 'fs';
import {gunzipSync} from 'zlib';
import {LiveModel, place} from './live/live_model.mjs';
import {nearby, insert, advance, ORIGIN} from './unity/traffic.mjs';
const roads = JSON.parse(gunzipSync(readFileSync('live/data/live_network.json.gz')));
const model = new LiveModel(roads, JSON.parse(readFileSync('live/data/live_demand.json')), 1);
const shift = [roads.meta.origin[0] - ORIGIN[0], roads.meta.origin[1] - ORIGIN[1]];
model.reset(17 * 3600, 5, 60);
const rows = nearby(model, -420, -120, shift), far = [], ids = new Set();
for (let i = 0; i < rows.length; i += 6) { far.push(Math.hypot(rows[i + 2] + 420, rows[i + 3] + 120)); ids.add(rows[i]); }
const v = model.vehicles.find(v => v.link.length > 200 && v.pos < 60 && v.link.queues[v.lane][0] === v && v.speed > 5);
const [x, y, angle] = place(v.link, v.pos + 80, v.lane), before = v.pos;
const car = {x: x + shift[0], z: y + shift[1], yaw: 90 - angle * 180 / Math.PI, speed: 0};
const count = model.vehicles.length;
advance(model, 20, car, shift);
const ghosts = () => model.links.flatMap(l => l.queues.flat()).filter(v => v.ghost).length;
console.log(JSON.stringify({rows: rows.length / 6, ids: ids.size, far: Math.max(...far), moved: v.pos - before, speed: v.speed,
  ghosts: ghosts(), counted: model.vehicles.some(v => v.ghost), wrongWay: insert(model, {...car, yaw: car.yaw + 180}, shift) !== null && ghosts()}));
"""


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    site = tmp_path_factory.mktemp("site")
    shutil.copytree(ROOT / "viewer/unity", site / "unity")
    shutil.copytree(ROOT / "viewer/data", site / "live/data")
    shutil.copy2(ROOT / "viewer/live_model.mjs", site / "live")
    (site / "check.mjs").write_text(SCRIPT, encoding="utf-8")
    run = subprocess.run(["node", "check.mjs"], cwd=site, capture_output=True, text=True, timeout=120, check=False)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_only_near_vehicles_are_sent_once_each(result):
    assert result["rows"] == result["ids"] > 50
    assert result["far"] <= 900


def test_traffic_stops_behind_a_parked_visitor(result):
    assert 40 < result["moved"] < 80 and result["speed"] < .5


def test_the_visitor_is_never_counted_as_traffic(result):
    assert result["ghosts"] == 0 and not result["counted"]


def test_page_says_what_is_simulated():
    page = (ROOT / "viewer/unity/index.html").read_text(encoding="utf-8")
    for words in ("Simulated, not measured", "OpenStreetMap contributors", "Copernicus Sentinel", "come from SUMO, not from this page"):
        assert words in page
