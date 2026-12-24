import gzip
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VIEWER = ROOT / "viewer"


@pytest.fixture(scope="module")
def checks():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    done = subprocess.run([node, str(Path(__file__).with_name("live_model_check.mjs"))],
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_clock_is_kathmandu_time(checks):
    assert checks["clock"] == {"second": 15 * 60, "weekday": 5}  # 18:30 UTC Thursday is 00:15 Friday
    assert checks["epoch"] == {"second": 5 * 3600 + 45 * 60, "weekday": 4}


def test_vehicles_stay_in_order_and_queues_stay_bounded(checks):
    for run in (checks["peak"], checks["night"]):
        assert run["bad"] == 0
        assert run["vehicles"] == pytest.approx(run["wanted"], rel=0.02)
        assert run["finished"] > run["vehicles"]
        assert run["removed"] < 0.005 * run["finished"]
    assert checks["peak"]["kmh"] < checks["night"]["kmh"]
    assert checks["crossedOnRed"] == 0


def test_same_seed_repeats(checks):
    assert checks["night"] == checks["again"] != checks["other"]


def test_traffic_keeps_left_and_bad_demand_is_refused(checks):
    assert checks["laneZeroOnLeft"]
    assert checks["refused"] == [True] * 4
    assert checks["saturday"] == pytest.approx(0.7 * checks["weekday"], abs=1)


def test_demand_matches_the_published_ratios_and_is_labelled():
    demand = json.loads((VIEWER / "data/live_demand.json").read_text(encoding="utf-8"))
    share = demand["hourly_percent"]
    assert sum(share) == pytest.approx(100)
    assert 100 / sum(share[7:19]) == pytest.approx(1.18, abs=0.005)
    assert 100 / sum(share[6:22]) == pytest.approx(1.04, abs=0.005)
    assert demand["basis"] == "assumed" and demand["assumptions"]
    page = (VIEWER / "live.html").read_text(encoding="utf-8")
    assert "Simulated, not measured." in page and "openstreetmap.org/copyright" in page


def test_network_file_is_consistent():
    data = json.loads(gzip.decompress((VIEWER / "data/live_network.json.gz").read_bytes()))
    assert data["meta"]["net_sha256"] == "053f1dd9a41e7e39dcc6026274ef0f31956e4e26d79e54c445522764215fa914"
    roads, follow = data["roads"], data["next"]
    assert len(roads) == len(follow) == 2377
    assert all(follow) and all(0 <= b < len(roads) for row in follow for b in row)
