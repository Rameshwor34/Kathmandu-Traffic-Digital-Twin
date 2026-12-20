"""Regional mesh invariants, plus a full binary audit when local assets exist."""
from pathlib import Path
import struct

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "unity/KTDT/Assets/StreamingAssets/Valley"


@pytest.fixture
def baker(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT/"scripts"))
    import bake_explorer
    return bake_explorer


def test_road_widths(baker):
    tags = {"highway": "primary"}
    assert baker.width(tags) == 8
    assert baker.width(dict(tags, lanes="3")) == pytest.approx(9.6)
    assert baker.width(dict(tags, lanes="3", width="7.5 m")) == 7.5
    assert baker.width(dict(tags, width="unknown")) == 8
    assert baker.width(dict(tags, width="900")) == 32


def test_ribbon_has_continuous_mitres(baker):
    p = np.array([[0., 0.], [0., 5.], [5., 5.]])
    q = baker.ribbon(p, -2, 2)
    assert q.shape == (2, 4, 2)
    np.testing.assert_allclose(q[0, [1, 3]], q[1, [0, 2]])
    np.testing.assert_allclose(q[0, [0, 2]], [[-2, 0], [2, 0]])
    assert np.isfinite(baker.ribbon(p[[0, 1, 0]], -2, 2)).all()


@pytest.mark.skipif(not (DATA/"streets.bin").exists(), reason="local regional bake absent")
def test_all_batches_inside_surface(baker):
    with (DATA/"surface.bin").open("rb") as f:
        magic, nx, nz, x, z = struct.unpack("<4s2i2f", f.read(20))
        assert (magic, nx, nz) == (b"KTV1", 1344, 1216)
        assert x == pytest.approx(baker.X0) and z == pytest.approx(baker.Z0)
        heights = np.fromfile(f, dtype="<f4")
        assert len(heights) == (nx+1)*(nz+1) and np.isfinite(heights).all()
    seen = set()
    with (DATA/"streets.bin").open("rb") as f:
        magic, n = struct.unpack("<4si", f.read(8))
        assert magic == b"KTR1" and n > 0
        for _ in range(n):
            code, kind, count = struct.unpack("<3i", f.read(12))
            assert (code, kind) not in seen
            seen.add((code, kind))
            assert 0 <= code < 42*38 and kind in range(3) and 0 < count <= 500000
            pts = np.fromfile(f, dtype="<f4", count=count*8).reshape(count, 4, 2)
            assert x <= pts[:, :, 0].min() <= pts[:, :, 0].max() <= x+30*nx
            assert z-30*nz <= pts[:, :, 1].min() <= pts[:, :, 1].max() <= z
            np.testing.assert_array_equal(np.floor((pts[:, 0, 0]-x)/960), code % 42)
            np.testing.assert_array_equal(np.floor((z-pts[:, 0, 1])/960), code // 42)
        assert not f.read(1)
    assert {kind for _, kind in seen} == {0, 1, 2}
