"""Tests for the SUMO environment and compatibility contract."""

from __future__ import annotations

import pytest

from traffic_twin.sumo.compatibility import (
    STATUS_AVAILABLE,
    STATUS_NOT_AVAILABLE,
    STATUS_UNSUPPORTED_VERSION,
    SUPPORTED_MAJOR_VERSIONS,
    SimulatorCompatibility,
    SimulatorUnavailable,
    ToolAvailability,
    probe_environment,
    require_simulation_available,
)


def _tool(name="sumo", path="/usr/bin/sumo", version="1.20.0", status=STATUS_AVAILABLE):
    return ToolAvailability(name=name, path=path, version=version, status=status)


def _available_tools():
    return (
        _tool(),
        _tool("netconvert", "/usr/bin/netconvert"),
        _tool("duarouter", None, None, STATUS_NOT_AVAILABLE),
    )


def _compat(**overrides):
    values = dict(
        status=STATUS_AVAILABLE,
        tools=_available_tools(),
        sumo_home="/opt/sumo",
        python_version="3.12.10",
        platform="win32",
        simulation_available=True,
    )
    values.update(overrides)
    return SimulatorCompatibility(**values)


def test_available_tool_must_record_its_path() -> None:
    with pytest.raises(ValueError, match="resolved path"):
        ToolAvailability(name="sumo", path=None, version="1.20.0", status=STATUS_AVAILABLE)


def test_unavailable_tool_must_not_record_a_path() -> None:
    with pytest.raises(ValueError, match="must not record a path"):
        ToolAvailability(name="sumo", path="/usr/bin/sumo", version=None, status=STATUS_NOT_AVAILABLE)


def test_tool_exposes_its_major_version() -> None:
    assert _tool().major_version == 1
    assert _tool(version=None).major_version is None


def test_simulation_cannot_be_available_without_a_supported_environment() -> None:
    with pytest.raises(ValueError, match="unless the environment is supported"):
        _compat(status=STATUS_NOT_AVAILABLE)


def test_probe_records_the_real_environment_without_installing() -> None:
    compatibility = probe_environment()
    assert compatibility.status in (
        STATUS_AVAILABLE,
        STATUS_NOT_AVAILABLE,
        STATUS_UNSUPPORTED_VERSION,
    )
    assert isinstance(compatibility.simulation_available, bool)
    if not compatibility.simulation_available:
        assert compatibility.notes, "an unavailable environment must explain itself"
    payload = compatibility.as_dict()
    assert payload["python_version"]
    assert set(payload["tools"]) >= {"sumo", "netconvert"}


def test_probe_reports_missing_tools_by_name() -> None:
    compatibility = probe_environment()
    missing = [
        name
        for name in ("sumo", "netconvert")
        if compatibility.tool(name) is None or not compatibility.tool(name).is_available
    ]
    if missing:
        assert any("NOT_RUN" in note for note in compatibility.notes)


def test_require_simulation_available_refuses_when_absent() -> None:
    compatibility = _compat(status=STATUS_NOT_AVAILABLE, simulation_available=False, notes=("missing sumo",))
    with pytest.raises(SimulatorUnavailable, match="not available"):
        require_simulation_available(compatibility)


def test_require_simulation_available_passes_when_present() -> None:
    require_simulation_available(_compat())


def test_supported_major_versions_are_declared() -> None:
    assert SUPPORTED_MAJOR_VERSIONS == (1,)
