"""Tests for the warm-up check (S6)."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_warmup.py"


def _module():
    spec = importlib.util.spec_from_file_location("check_warmup", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_growth_ignores_the_warmup():
    growth = _module().load_growth
    assert growth([0] * 10 + [50] * 20, 10) == 1.0
    assert growth([999] * 10 + [10] * 10 + [30] * 10, 10) == 3.0


def test_growth_needs_traffic_and_time_after_the_warmup():
    growth = _module().load_growth
    with pytest.raises(ValueError, match="longer"):
        growth([5] * 10, 10)
    with pytest.raises(ValueError, match="no traffic"):
        growth([5] * 10 + [0] * 10, 10)
