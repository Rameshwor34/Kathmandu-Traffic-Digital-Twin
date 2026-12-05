"""Tests for reproducible simulation configuration."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from traffic_twin.sumo.simulation_config import (
    SimulationConfig,
    SimulationConfigError,
)


def _config(**overrides) -> SimulationConfig:
    values = dict(
        network_path=Path("net.net.xml"),
        routes_path=Path("routes.rou.xml"),
        begin=0.0,
        end=1800.0,
        step_length=1.0,
        seed=42,
    )
    values.update(overrides)
    return SimulationConfig(**values)


def test_the_config_pins_the_seed_and_window() -> None:
    payload = _config().as_dict()
    assert payload["seed"] == 42
    assert payload["step_length"] == 1.0
    assert _config().duration == 1800.0


def test_an_inverted_window_is_refused() -> None:
    with pytest.raises(SimulationConfigError, match="after begin"):
        _config(begin=10.0, end=0.0)


def test_an_unsupported_step_length_is_refused() -> None:
    with pytest.raises(SimulationConfigError, match="not one of the supported values"):
        _config(step_length=0.7)


def test_a_zero_step_length_is_refused() -> None:
    with pytest.raises(SimulationConfigError, match="finite and positive"):
        _config(step_length=0.0)


def test_a_non_integer_seed_is_refused() -> None:
    with pytest.raises(SimulationConfigError, match="integer"):
        _config(seed="42")  # type: ignore[arg-type]


def test_at_least_one_output_is_required() -> None:
    with pytest.raises(SimulationConfigError, match="at least one output"):
        _config(outputs={})


def test_the_fingerprint_is_stable_and_sensitive_to_the_seed() -> None:
    assert _config().fingerprint() == _config().fingerprint()
    assert _config().fingerprint() != _config(seed=7).fingerprint()
    assert len(_config().fingerprint()) == 64


def test_the_fingerprint_ignores_provenance_notes() -> None:
    assert _config().fingerprint() == _config(provenance={"note": "other"}).fingerprint()


def test_missing_inputs_are_reported_by_label(tmp_path) -> None:
    config = _config(network_path=tmp_path / "net.net.xml", routes_path=tmp_path / "r.rou.xml")
    with pytest.raises(SimulationConfigError, match="network file does not exist"):
        config.require_inputs()


def test_present_inputs_pass(tmp_path) -> None:
    network = tmp_path / "net.net.xml"
    routes = tmp_path / "routes.rou.xml"
    network.write_text("<net/>", encoding="utf-8")
    routes.write_text("<routes/>", encoding="utf-8")
    _config(network_path=network, routes_path=routes).require_inputs()


def test_the_config_xml_carries_every_pinned_value(tmp_path) -> None:
    written = _config().write_config(tmp_path / "run.sumocfg")
    root = ET.parse(written).getroot()
    assert root.tag == "configuration"
    assert root.find("processing/seed").get("value") == "42"
    assert root.find("time/step-length").get("value") == "1"
    assert root.find("input/net-file").get("value") == "net.net.xml"
    assert root.find("output/tripinfo-output").get("value") == "tripinfo.xml"


def test_writing_the_config_refuses_to_overwrite(tmp_path) -> None:
    from traffic_twin.sumo.writer import SerializationError

    _config().write_config(tmp_path / "run.sumocfg")
    with pytest.raises(SerializationError):
        _config().write_config(tmp_path / "run.sumocfg")
