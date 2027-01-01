"""Projection samples, wall order, and invalidation on source changes."""
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np
import pytest

sh = pytest.importorskip("shapely", minversion="2.0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_exposure import bake, classify, decode


def test_winding_and_clearance():
    edges = np.array([[0, 0, 10, 0], [10, 0, 0, 0]], float)
    interior = sh.box(0, 0, 10, 4)
    assert classify(edges, sh.STRtree([interior])).tolist() == [1, 2]
    for other, expected in [(sh.box(0, -4, 10, 0), 3),
                            (sh.box(0, -4, 10, -.4), 0),
                            (sh.box(0, -4, 3, 0), 0)]:
        assert classify(edges, sh.STRtree([interior, other])).tolist() == [expected]*2


def test_multi_chunk_cross_tile(tmp_path):
    folder = tmp_path/"tiles"
    folder.mkdir()
    manifest = {}
    for key, sign in [("1", 1), ("2", -1)]:
        data = struct.pack("<ii16f", 1, 1, 0, 0, 10, 0, 0, 0, 10, 0,
                           0, 0, 10, 0, 5, sign*10, 10, 0)
        (folder/(key+".bin")).write_bytes(data*2)
        manifest[key] = hashlib.sha256(data*2).hexdigest()
    (tmp_path/"tiles.json").write_text(json.dumps({"tiles": manifest}))
    bake(tmp_path)
    blob = (tmp_path/"exposure.bin").read_bytes()
    assert blob[36:-32] == b"".join(struct.pack("<iiBB", k, 2, 3, 3) for k in (1, 2))
    assert hashlib.sha256(blob[:-32]).digest() == blob[-32:]
    (folder/"2.bin").write_bytes(data)
    with pytest.raises(ValueError, match="stale"):
        bake(tmp_path)
    assert (tmp_path/"exposure.bin").read_bytes() == blob


def test_truncated_chunk():
    with pytest.raises(ValueError):
        decode(struct.pack("<ii", 4, 5))
