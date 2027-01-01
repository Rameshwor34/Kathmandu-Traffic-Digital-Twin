"""Crossing bake accepts only short, straight and unsignalised candidates."""
from pathlib import Path
import sys

import pytest

pytest.importorskip("osmium")
pytest.importorskip("pyproj")
pytest.importorskip("shapely")
from shapely.geometry import LineString

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_crosswalks import acceptable


@pytest.mark.parametrize("tags", [
    {"bridge": "yes"}, {"tunnel": "yes"}, {"access": "private"}, {"layer": "-1"},
    {"crossing": "traffic_signals"}, {"crossing:signals": "yes"}, {"crossing": "no"},
])
def test_exclude(tags):
    assert not acceptable(LineString([(0, 0), (5, 0)]), tags)


def test_chord():
    assert acceptable(LineString([(0, 0), (2, .2), (5, 0)]), {})
    assert not acceptable(LineString([(0, 0), (2, .3), (5, 0)]), {})
    assert not acceptable(LineString([(0, 0), (3, 0)]), {})
    assert not acceptable(LineString([(0, 0), (25, 0)]), {})
