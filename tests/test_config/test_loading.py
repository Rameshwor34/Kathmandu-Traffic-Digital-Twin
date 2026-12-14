from pathlib import Path

import pytest

from traffic_twin.config import (
    ConfigError,
    load_config,
    resolve_project_path,
    validate_all_configs,
    validate_config,
)


ROOT = Path(__file__).resolve().parents[2]


def test_all_project_configs_load_and_cross_validate():
    configs = validate_all_configs(project_root=ROOT)
    assert set(configs) == {"network", "demand", "perception", "forecasting", "control"}
    assert configs["demand"]["demand_model"]["temporal_resolution_seconds"] == 900


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("schema_version: 1\nschema_version: 1\n", "duplicate YAML key"),
        ("schema_version: [", "malformed YAML"),
        ("- item\n", "root must be a mapping"),
        ("schema_version: 2\n", "schema_version must be 1"),
        ("schema_version: 1\ndemand_model:\n  temporal_resolution_seconds: 0\n", "must be positive"),
        ("schema_version: 1\ndemand_model: wrong-type\n", "demand_model must be a mapping"),
        (
            "schema_version: 1\ncontrol_pipeline:\n  execution_environment: real\ndeployment:\n  real_world_signal_access: true\n",
            "simulation_only",
        ),
    ],
)
def test_rejects_invalid_yaml_and_domain_values(tmp_path, content, message):
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_config(path)


def test_missing_file_has_clear_error(tmp_path):
    with pytest.raises(ConfigError, match="cannot read config"):
        load_config(tmp_path / "missing.yaml")


@pytest.mark.parametrize("path", ["../outside.yaml", "C:/outside.yaml"])
def test_project_paths_must_be_relative_and_contained(tmp_path, path):
    with pytest.raises(ConfigError):
        resolve_project_path(path, project_root=tmp_path)


def test_cross_config_rejects_missing_reference(tmp_path):
    import shutil

    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    forecasting = tmp_path / "configs/forecasting/forecasting.yaml"
    content = forecasting.read_text(encoding="utf-8").replace(
        "configs/demand/demand.yaml", "../missing.yaml"
    )
    forecasting.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid demand_config_reference"):
        validate_all_configs(project_root=tmp_path)


def test_cross_config_rejects_boundary_path_escape(tmp_path):
    import shutil

    shutil.copytree(ROOT / "configs", tmp_path / "configs")
    network = tmp_path / "configs/network/network.yaml"
    content = network.read_text(encoding="utf-8").replace(
        "configs/boundaries/kathmandu_valley_5mun.geojson", "../../outside.geojson"
    )
    network.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid project-relative path"):
        validate_all_configs(project_root=tmp_path)


def _valid_motor_vehicle_config():
    return {
        "schema_version": 1,
        "osm_extraction": {
            "provider": "OpenStreetMap",
            "network_type": "motor_vehicle",
            "road_selection_policy": "kathmandu_mixed_motor_vehicle_v1",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
            "custom_filter": None,
            "preserve_access_tags": [
                "access",
                "vehicle",
                "motor_vehicle",
                "motorcar",
                "motorcycle",
                "moped",
                "bus",
                "psv",
                "hgv",
                "goods",
                "motor_vehicle:conditional",
                "vehicle:conditional",
                "access:conditional",
            ],
        },
    }


def test_validates_versioned_motor_vehicle_policy():
    config = _valid_motor_vehicle_config()
    validate_config(config)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda c: c["osm_extraction"].update(network_type="drive"),
            "network_type must be 'motor_vehicle'",
        ),
        (
            lambda c: c["osm_extraction"].update(road_selection_policy="unknown"),
            "unsupported or missing road_selection_policy",
        ),
        (
            lambda c: c["osm_extraction"].update(truncate_by_edge="true"),
            "truncate_by_edge must be a boolean",
        ),
        (
            lambda c: c["osm_extraction"].update(custom_filter="[highway]"),
            "custom_filter must be null",
        ),
        (
            lambda c: c["osm_extraction"].update(
                preserve_access_tags=["access", "access", "vehicle", "motor_vehicle", "motorcar"]
            ),
            "must not contain duplicates",
        ),
        (
            lambda c: c["osm_extraction"].update(
                preserve_access_tags=["access", "vehicle", "motorcar"]
            ),
            "missing required tags",
        ),
        (
            lambda c: c["osm_extraction"].update(preserve_access_tags="access"),
            "must be a list",
        ),
        (
            lambda c: c["osm_extraction"].update(provider=" "),
            "provider must be a non-empty string",
        ),
    ],
)
def test_rejects_invalid_motor_vehicle_policy(mutate, message):
    config = _valid_motor_vehicle_config()
    mutate(config)

    with pytest.raises(ConfigError, match=message):
        validate_config(config)


def test_network_configuration_declares_mixed_vehicle_policy():
    config = load_config(
        ROOT / "configs/network/network.yaml",
        project_root=ROOT,
    )

    settings = config["osm_extraction"]
    assert settings["network_type"] == "motor_vehicle"
    assert settings["road_selection_policy"] == (
        "kathmandu_mixed_motor_vehicle_v1"
    )
    assert set(settings["preserve_access_tags"]) == {
        "access",
        "vehicle",
        "motor_vehicle",
        "motorcar",
        "motorcycle",
        "moped",
        "bus",
        "psv",
        "hgv",
        "goods",
        "motor_vehicle:conditional",
        "vehicle:conditional",
        "access:conditional",
    }
