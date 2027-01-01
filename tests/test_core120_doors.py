"""Mapped entrances must straddle the boundary with a clear outer landing."""
from pathlib import Path
import sys

import numpy as np
import pytest

sh = pytest.importorskip("shapely", minversion="2.0")
pytest.importorskip("osmium")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_doors import align


@pytest.mark.parametrize("reverse", [False, True])
def test_orientation(reverse):
    edge = np.array([[0., 0.], [4., 0.]])
    if reverse:
        edge = edge[::-1]
    tree = sh.STRtree([sh.box(0, 0, 4, 5)])
    p, n = align(np.array([2., .2]), edge, tree)
    assert np.allclose(p, [2, 0]) and np.allclose(n, [0, -1])
    assert align(np.array([2., .5]), edge, tree) is None
    assert align(np.array([.2, 0]), edge, tree) is None


def test_obstructed_landing():
    tree = sh.STRtree([sh.box(0, 0, 4, 5), sh.box(0, -3, 4, -.45)])
    assert align(np.array([2., 0]), np.array([[0., 0.], [4., 0.]]), tree) is None
