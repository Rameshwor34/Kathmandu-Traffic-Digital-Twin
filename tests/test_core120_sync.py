import gzip
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import core120_sync as sync


def model(stamp=1700000000, **changes):
    current = dict(time=stamp, interval=900, temperature_2m=12.5, precipitation=.6, rain=.2,
                   visibility=5000, is_day=1, cloud_cover=50, weather_code=61)
    current.update(changes)
    units = dict(time="unixtime", interval="seconds", temperature_2m="°C", precipitation="mm",
                 rain="mm", visibility="m", is_day="", cloud_cover="%", weather_code="wmo code")
    return json.dumps(dict(latitude=27.71, longitude=85.32, current=current, utc_offset_seconds=0,
                           current_units=units)).encode()


def fail(url):
    raise TimeoutError("internal URL with secret")


def test_opt_out_and_offline(tmp_path):
    result = sync.update(tmp_path, 1700000010, offline=True)
    assert all(result[k]["status"] == "unavailable" for k in sync.FEEDS)
    assert result["traffic"] == {"kind": "simulated", "status": "offline_replay"}
    assert result["signals"]["status"] == "unavailable"
    assert json.loads((tmp_path/"sync.json").read_text()) == result


def test_weather_expiry_and_interruption():
    now = 1700000000
    good = sync.refresh("weather", {}, now+4, get=lambda _: model())
    assert good["kind"] == "model" and good["rain_mm"] == .2 and good["interval_s"] == 900
    assert good["status"] == "fresh" and good["expires_unix"] == now+3600
    assert sync.refresh("weather", good, now+899, get=fail) == good
    kept = sync.refresh("weather", good, now+1900, get=fail)
    assert kept["status"] == "fresh" and kept["error"] == "TimeoutError"
    assert "secret" not in str(kept)
    assert sync.refresh("weather", kept, now+3600, offline=True)["status"] == "stale"
    assert sync.refresh("weather", good, now-20, offline=True)["status"] == "stale"
    assert sync.refresh("weather", {}, now, get=fail)["status"] == "unavailable"
    assert sync.refresh("weather", good, now+1200, get=lambda _: model(now-10))["valid_unix"] == now


@pytest.mark.parametrize("changes", [{"rain": -1}, {"visibility": None}, {"is_day": 2},
                                     {"time": 1800000000}, {"cloud_cover": float("nan")}])
def test_reject_bad_weather(changes):
    result = sync.refresh("weather", {}, 1700000000, get=lambda _: model(**changes))
    assert result["status"] == "unavailable" and "valid_unix" not in result


def test_keep_only_correct_satellite_collection():
    item = {"id": "S2A_MSIL2A_20261120T050021_N0513_R119_T45RUL", "bbox": list(sync.BBOX),
            "collection": "sentinel-2-l2a", "properties": {"datetime": "2026-11-20T05:00:21Z",
                                                         "eo:cloud_cover": 15.1}}
    other = dict(item, collection="other")
    earlier = dict(item, properties={"datetime": "2026-11-18T05:00:21Z", "eo:cloud_cover": .1})
    selected = sync.satellite(json.dumps({"features": [other, earlier, item]}))
    assert selected["scene_cloud_pct"] == 15.1
    with pytest.raises(ValueError):
        sync.satellite(json.dumps({"features": [other]}))


def test_replication_state_and_bounds(tmp_path):
    payload = b"# example\ntimestamp=2026-11-27T21\\:21\\:21Z\nsequenceNumber=4506\n"
    assert sync.state(payload)["timestamp"] == "2026-11-27T21:21:21Z"
    assert sync.diff_url(4506).endswith("/000/004/506")
    with pytest.raises(ValueError):
        sync.stage(tmp_path, 4506, 4547)
    with pytest.raises(ValueError):
        sync.decode_diff(gzip.compress(b"x"*2048), 512)


def test_diff_reuse_and_deletion(tmp_path, monkeypatch):
    raw = (b'<osmChange><create><node id="1" version="1"/></create>'
           b'<modify><way id="1" version="3"/></modify>'
           b'<delete><node id="1" version="2"/></delete></osmChange>')
    changed = {}
    sync.track_versions(raw, changed)
    assert changed == {("n", 1): None, ("w", 1): 3}
    monkeypatch.setattr(sync, "fetch", lambda url, size: gzip.compress(raw))
    records = sync.stage(tmp_path, 10, 12)
    monkeypatch.setattr(sync, "fetch", lambda *_: pytest.fail("cache ignored"))
    assert [r["sequence"] for r in records] == [11, 12]
    assert sync.stage(tmp_path, 10, 12) == records
    (tmp_path/"11.osc.gz").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="cached diff changed"):
        sync.stage(tmp_path, 10, 12)
