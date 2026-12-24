"""Assumed houses (scripts/house_styles.py) and mapped objects (scripts/bake_objects.py)."""
import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

shp = pytest.importorskip("shapely", minversion="2.1")
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/"unity/KTDT/Assets/StreamingAssets/Valley"
sys.path.insert(0, str(ROOT/"scripts"))
import bake_objects as objects  # noqa: E402
import house_styles as houses  # noqa: E402


def volume(triangles):
    t = np.asarray(triangles, float).reshape(-1, 3, 3)
    return float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)


def test_shapes_are_closed_and_face_outwards():
    assert volume(objects.block(0, 1, 0, 2, 3, 4, .4)) == pytest.approx(24)
    assert volume(objects.beam((0, 0, 0), (0, 0, 5), .4)) > 0
    assert volume(objects.cone(0, 0, 0, 2, 1, 1, 16)) == pytest.approx(2*np.pi, rel=.03)
    assert volume(objects.ellipsoid(0, 0, 0, 1, 1)) == pytest.approx(4*np.pi/3, rel=.2)  # eight coarse sides


def test_bridge_profile_is_a_taut_string():
    s = np.arange(7.)
    ground = np.array([5, 4, 1, 0, 1, 6, 5.])
    deck = objects.upper_hull(s, ground)
    assert (deck >= ground - 1e-9).all() and deck[0] == 5 and deck[-1] == 5
    assert (np.diff(deck, 2) <= 1e-9).all()


def table(levels_dense=5., levels_open=1.):
    rng = np.random.default_rng(1)
    dense, open_ = rng.uniform(0, 300, (400, 2)), rng.uniform(5000, 9000, (400, 2))
    levels = np.r_[np.full(400, levels_dense), np.full(400, levels_open)]
    return houses.Storeys(np.r_[dense, open_], np.full(800, 90.), ["house"]*800, levels)


def test_missing_storeys_come_from_similar_mapped_houses():
    t = table()
    assert t.donors == 800
    dense = t.density(np.array([[150., 150.]]))
    assert dense[0] > .3 and t.density(np.array([[7000., 7000.]]))[0] < .05
    assert set(t.pick(np.arange(50), np.full(50, 90.), np.repeat(dense, 50))) == {5}
    assert set(t.pick(np.arange(50), np.full(50, 90.), np.zeros(50))) == {1}
    ids = np.arange(1, 5000)
    assert (houses.draw(ids, 1) == houses.draw(ids, 1)).all()
    assert abs(houses.draw(ids, 1).mean() - .5) < .02
    assert abs(np.corrcoef(houses.draw(ids, 1), houses.draw(ids, 2))[0, 1]) < .05


def test_fronts_face_the_road():
    mid = np.array([[5., 0], [10, 5], [5, 10], [0, 5]])
    normal = np.array([[0., -1], [1, 0], [0, 1], [-1, 0]])
    road = shp.STRtree(shp.points(np.arange(-20, 30, 2.), -6.))
    assert houses.fronts(mid, normal, np.full(4, 10.), np.zeros(4, int), road).tolist() == [True, False, False, False]
    far = shp.STRtree(shp.points([[500., 500.]]))
    assert houses.fronts(mid, normal, np.array([10, 12, 10, 11.]), np.zeros(4, int), far).tolist() == [False, True, False, False]


def test_rooms_stay_on_their_own_roof():
    polys = np.array([shp.box(i*20, 0, i*20+9, 12) for i in range(200)])
    owner, shape, tall, base = houses.on_top(polys, np.arange(1, 201), np.tile([0., 1.], (200, 1)))
    assert len(owner) > 100
    assert shp.within(shape, polys[owner]).all()
    assert set(np.round(tall, 1)) == {2.4, 3.0} and set(base) == {0., 3.}
    # The open terrace is on the road side.
    rooms = shape[tall == 3]
    assert (shp.bounds(rooms)[:, 1] > 3).all()


@pytest.mark.skipif(not (DATA/"objects.bin").exists(), reason="mapped objects absent")
def test_all_mapped_objects():
    stats = json.loads((ROOT/"research/results/explorer/objects.json").read_text())
    triangles = 0
    with (DATA/"objects.bin").open("rb") as f:
        magic, cells, colours = struct.unpack("<4s2i", f.read(12))
        assert magic == b"KTO1" and cells == stats["tiles"]
        f.seek(colours*4, 1)
        for _ in range(cells):
            cell, solid, water = struct.unpack("<3i", f.read(12))
            assert 0 <= cell < 84*76
            rows = np.fromfile(f, np.dtype([("p", "<f4", 9), ("c", "<i4")]), solid+water)
            assert np.isfinite(rows["p"]).all() and rows["c"].min() >= 0 and rows["c"].max() < colours
            triangles += solid+water
        assert not f.read(1)
    assert triangles == stats["triangles"]
    with (DATA/"bridges.bin").open("rb") as f:
        magic, n = struct.unpack("<4si", f.read(8))
        assert magic == b"KTP1" and n == stats["bridges"]
        for _ in range(n):
            k, half, walkway = struct.unpack("<ifi", f.read(12))
            assert k >= 2 and .5 < half < 20 and walkway in (0, 1)
            assert np.isfinite(np.fromfile(f, "<f4", 3*k)).all()
        assert not f.read(1)
