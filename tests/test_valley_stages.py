import gzip
import hashlib
import json
import struct

import numpy as np
import pytest

from ktdt.bake_replay import bake
from ktdt.milestones import CLIP, ROOT


def test_recording_round_trip(tmp_path):
    out = tmp_path / "sample.ktdt"
    bake(CLIP, None, out)
    raw = out.read_bytes()
    assert hashlib.sha256(raw[:-32]).digest() == raw[-32:]
    magic, version, size = struct.unpack_from("<4sII", raw)
    assert (magic, version) == (b"KTDT", 1)
    meta = json.loads(raw[12:12+size])
    assert meta["source"] == hashlib.sha256(CLIP.read_bytes()).hexdigest()
    assert meta["frames"] == 121
    offset = 12 + size
    for index in range(meta["frames"]):
        time, count, length = struct.unpack_from("<dII", raw, offset)
        assert time == 1800 + index
        offset += 16
        signals = json.loads(raw[offset:offset+length])
        assert len(signals["queues"]) == 4
        offset += length + count * struct.calcsize("<IBffff")
    assert offset == len(raw) - 32
    data = json.loads(gzip.decompress(CLIP.read_bytes()))
    frames = data["runs"]["actuated"]["frames"]
    frames[1]["time"] = frames[0]["time"]
    bad = tmp_path / "bad.gz"
    bad.write_bytes(gzip.compress(json.dumps(data).encode()))
    with pytest.raises(ValueError, match="timestamp"):
        bake(bad, None, out)
    assert out.read_bytes() == raw


def test_forecast_horizon_and_neighbour_order(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from train_m18 import samples
    trace = np.arange(2400)[:, None] + np.arange(4)
    x, y = samples([trace], np.eye(4)[::-1])
    np.testing.assert_allclose(x[0]*50, [660, 630, 600, 663, 633, 603])
    np.testing.assert_allclose(y[[0, -1], 0]*50, [690, 2402])
    assert x.shape == (1710*4, 6)
