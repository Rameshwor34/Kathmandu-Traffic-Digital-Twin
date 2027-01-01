"""Check fixture coverage, order invariance and analytical braking reference."""
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
from core120_arc_audit import ROOT, arcs, brakes, read


def test_complete_arcs():
    data = read(ROOT/"arcs.csv")
    assert arcs(data) == (324, 11.7)
    with pytest.raises(ValueError, match="Incomplete"):
        arcs(data[:-1])
    data[0]["time"] = ".25"
    with pytest.raises(ValueError, match="Order"):
        arcs(data)
    data[0]["contact"] = "True"
    with pytest.raises(ValueError, match="Unresolved"):
        arcs(data)


def test_reference_stops():
    data = read(ROOT/"braking.csv")
    brakes(data)
    with pytest.raises(ValueError, match="Incomplete"):
        brakes(data[1:])
    data[1]["distance"] = "0"
    with pytest.raises(ValueError, match="Inconsistent"):
        brakes(data)
