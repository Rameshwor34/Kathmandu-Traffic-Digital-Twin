"""Tests for the controlled simulation runner and result ingestion.

SUMO is not installed here, so the default outcome in this environment is
``NOT_RUN``. The failure and ingestion paths are exercised without claiming that
SUMO itself ran.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from traffic_twin.sumo.compatibility import (
    STATUS_AVAILABLE,
    STATUS_NOT_AVAILABLE,
    SimulatorCompatibility,
    ToolAvailability,
)
from traffic_twin.sumo.runner import (
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_NOT_RUN,
    STATUS_TIMED_OUT,
    RunnerError,
    SimulationResult,
    ingest_tripinfo,
    run_simulation,
)
from traffic_twin.sumo.simulation_config import SimulationConfig


def _config(tmp_path, **overrides) -> SimulationConfig:
    network = tmp_path / "net.net.xml"
    routes = tmp_path / "routes.rou.xml"
    network.write_text("<net/>", encoding="utf-8")
    routes.write_text("<routes/>", encoding="utf-8")
    values = dict(
        network_path=network,
        routes_path=routes,
        outputs={"tripinfo-output": "tripinfo.xml"},
    )
    values.update(overrides)
    return SimulationConfig(**values)


def _absent() -> SimulatorCompatibility:
    return SimulatorCompatibility(
        status=STATUS_NOT_AVAILABLE,
        tools=(
            ToolAvailability("sumo", None, None, STATUS_NOT_AVAILABLE),
            ToolAvailability("netconvert", None, None, STATUS_NOT_AVAILABLE),
        ),
        sumo_home=None,
        python_version="3.12.10",
        platform="win32",
        simulation_available=False,
        notes=("missing required SUMO tool(s): sumo, netconvert",),
    )


def _present(path: str) -> SimulatorCompatibility:
    return SimulatorCompatibility(
        status=STATUS_AVAILABLE,
        tools=(
            ToolAvailability("sumo", path, "1.20.0", STATUS_AVAILABLE),
            ToolAvailability("netconvert", path, "1.20.0", STATUS_AVAILABLE),
        ),
        sumo_home="/opt/sumo",
        python_version="3.12.10",
        platform="win32",
        simulation_available=True,
    )


def test_an_absent_simulator_yields_not_run_with_a_reason(tmp_path) -> None:
    result = run_simulation(_config(tmp_path), compatibility=_absent())
    assert result.status == STATUS_NOT_RUN
    assert result.executed is False
    assert result.metrics is None
    assert "not available" in result.reason
    assert result.config_fingerprint
    assert result.provenance["simulation"] == "not run"


def test_a_not_run_result_cannot_carry_metrics() -> None:
    with pytest.raises(RunnerError, match="only be recorded for a completed"):
        SimulationResult(status=STATUS_NOT_RUN, executed=False, metrics={"vehicle_count": 1})


def test_a_completed_result_needs_metrics_and_their_source() -> None:
    with pytest.raises(RunnerError, match="must record its metrics"):
        SimulationResult(status=STATUS_COMPLETED, executed=True, command=("sumo",))


def test_a_completed_result_needs_a_command() -> None:
    with pytest.raises(RunnerError, match="command it ran"):
        SimulationResult(
            status=STATUS_COMPLETED,
            executed=True,
            metrics={"vehicle_count": 1},
            metrics_source="tripinfo.xml",
        )


def test_an_unknown_status_is_refused() -> None:
    with pytest.raises(RunnerError, match="unknown simulation status"):
        SimulationResult(status="MAYBE", executed=False)


def test_a_zero_timeout_is_refused(tmp_path) -> None:
    with pytest.raises(RunnerError, match="timeout"):
        run_simulation(_config(tmp_path), compatibility=_absent(), timeout=0)


def test_missing_inputs_are_refused_before_execution(tmp_path) -> None:
    config = SimulationConfig(
        network_path=tmp_path / "absent.net.xml", routes_path=tmp_path / "absent.rou.xml"
    )
    with pytest.raises(RunnerError, match="does not exist"):
        run_simulation(config, compatibility=_present(sys.executable))


def test_the_config_file_is_required(tmp_path) -> None:
    with pytest.raises(RunnerError, match="config_path is required"):
        run_simulation(_config(tmp_path), compatibility=_present(sys.executable))


def test_a_non_zero_exit_is_reported_as_failed(tmp_path) -> None:
    """A stand-in executable that exits non-zero, standing in for a SUMO failure."""
    config = _config(tmp_path)
    config_path = config.write_config(tmp_path / "run.sumocfg")
    result = run_simulation(
        config,
        compatibility=_present(sys.executable),
        config_path=config_path,
        timeout=60,
    )
    assert result.status == STATUS_FAILED
    assert result.executed is True
    assert result.exit_code != 0
    assert result.metrics is None
    assert result.command[0] == sys.executable


def test_an_explicit_executable_must_exist(tmp_path) -> None:
    with pytest.raises(RunnerError, match="does not exist"):
        run_simulation(
            _config(tmp_path),
            compatibility=_present(sys.executable),
            sumo_executable=tmp_path / "absent-sumo",
            config_path=tmp_path / "run.sumocfg",
        )


@pytest.mark.skipif(os.name != "nt", reason="stand-in launcher is a Windows batch file")
def test_a_completed_run_ingests_its_tripinfo(tmp_path) -> None:
    config = _config(tmp_path)
    config_path = config.write_config(tmp_path / "run.sumocfg")
    stand_in = tmp_path / "stand_in_sumo.bat"
    stand_in.write_text(
        "@echo off\r\n"
        "> tripinfo.xml echo ^<tripinfos^>"
        " ^<tripinfo id=\"v0\" duration=\"12\" waitingTime=\"3\" timeLoss=\"4\"/^>"
        " ^<tripinfo id=\"v1\" duration=\"18\" waitingTime=\"5\" timeLoss=\"6\"/^>"
        " ^</tripinfos^>\r\n",
        encoding="ascii",
    )
    result = run_simulation(
        config,
        compatibility=_present(str(stand_in)),
        config_path=config_path,
        timeout=60,
    )
    assert result.status == STATUS_COMPLETED
    assert result.metrics["vehicle_count"] == 2
    assert result.metrics["mean_travel_time"] == pytest.approx(15.0)
    assert result.provenance["metrics_are_simulated"] is True
    assert Path(result.metrics_source).name == "tripinfo.xml"


def test_tripinfo_ingestion_summarises_completed_trips(tmp_path) -> None:
    path = tmp_path / "tripinfo.xml"
    path.write_text(
        '<tripinfos><tripinfo id="a" duration="10" waitingTime="2" timeLoss="3"/>'
        '<tripinfo id="b" duration="20" waitingTime="4" timeLoss="5"/></tripinfos>',
        encoding="utf-8",
    )
    metrics = ingest_tripinfo(path)
    assert metrics == {
        "vehicle_count": 2,
        "mean_travel_time": 15.0,
        "mean_waiting_time": 3.0,
        "mean_time_loss": 4.0,
        "total_travel_time": 30.0,
    }


def test_empty_tripinfo_is_an_error_not_a_zero(tmp_path) -> None:
    path = tmp_path / "tripinfo.xml"
    path.write_text("<tripinfos/>", encoding="utf-8")
    with pytest.raises(RunnerError, match="no completed trips"):
        ingest_tripinfo(path)


def test_unreadable_tripinfo_is_reported(tmp_path) -> None:
    path = tmp_path / "tripinfo.xml"
    path.write_text("not xml", encoding="utf-8")
    with pytest.raises(RunnerError, match="could not read"):
        ingest_tripinfo(path)


def test_timed_out_status_is_part_of_the_contract() -> None:
    result = SimulationResult(status=STATUS_TIMED_OUT, executed=True, command=("sumo",))
    assert result.is_simulation_result is False
    assert result.as_dict()["metrics"] is None
