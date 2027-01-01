"""Synthetic HDRP geometry exercises photo alignment without private caches."""
from pathlib import Path
import struct
import sys

import numpy as np
import pytest

sh = pytest.importorskip("shapely", minversion="2.0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_photo_audit import asphalt, offsets


def rectangle(x0, y0, x1, y1):
    corners = np.array([[x0, y0], [x1, y0], [x0, y1], [x1, y1]], float)
    return corners[[[0, 1, 2], [3, 2, 1]]]


def test_union_depth_and_model_adjustment():
    roads = [rectangle(-10, -10, 10, 10)]
    roofs = [rectangle(-2, -2, 2, 2)]
    points = np.array([[0, 0], [2, 1], [2.44, 1], [2.46, 1], [12, 1]])
    gap, depth, model = offsets(points, roads, roofs)
    # (0, 0) is on a triangle seam, two metres from the actual roof boundary.
    assert depth.tolist() == [2, 0, 0, 0, 0]
    assert gap.tolist() == [0, 0, 0, 0, 2]
    assert np.array_equal(model[3:], points[3:])
    assert np.all(sh.distance(sh.points(model[:3]), sh.box(-2, -2, 2, 2)) >= .5)
    assert np.all(sh.contains(sh.box(-10, -10, 10, 10), sh.points(model[:3])))
    assert np.allclose(points[0], [0, 0])


def test_road_farther_than_allowed():
    with pytest.raises(ValueError, match="5 m"):
        offsets([[0, 0]], [rectangle(4, 4, 8, 8)], [rectangle(-1, -1, 1, 1)])


def test_invalid_camera_and_missing_road():
    with pytest.raises(ValueError, match="finite"):
        offsets([[float("nan"), 2]], [], [])
    with pytest.raises(ValueError, match="No nearby"):
        offsets([[0, 0]], [rectangle(120, 0, 130, 1)], [])


def test_street_layers_and_long_strip(tmp_path):
    path = tmp_path/"streets.bin"
    header = struct.pack("<4si", b"KTR1", 3)
    batches = b"".join(struct.pack("<iii8f", 0, kind, 1, -300, y, 300, y, -300, y+2, 300, y+2)
                       for kind, y in [(0, 0), (1, 2), (2, 4)])
    path.write_bytes(header+batches)
    gap, _, _ = offsets([[1, 1], [1, 3], [1, 5]], asphalt(path), [])
    assert gap.tolist() == [0, 1, 3]
    path.write_bytes(header+batches[:-1])
    with pytest.raises(ValueError, match="batch size"):
        list(asphalt(path))
