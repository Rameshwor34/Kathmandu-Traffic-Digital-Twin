"""Tests for the optional M2-U1 AOI config contract (backward compatible)."""

import pytest

from traffic_twin.config import ConfigError, load_config, validate_all_configs, validate_config
from traffic_twin.extraction.policy import REQUIRED_ACCESS_TAGS


def _minimal_config(**osm_overrides):
    settings = {
        "provider": "OpenStreetMap",
        "network_type": "motor_vehicle",
        "road_selection_policy": "kathmandu_mixed_motor_vehicle_v1",
        "simplify": True,
        "retain_all": True,
        "truncate_by_edge": True,
        "custom_filter": None,
        "preserve_access_tags": sorted(REQUIRED_ACCESS_TAGS),
    }
    settings.update(osm_overrides)
    return {"schema_version": 1, "osm_extraction": settings}


def test_absent_optional_fields_still_valid():
    validate_config(_minimal_config())


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"tier": "L4_everything"}, "tier"),
        ({"tier": 1}, "tier"),
        ({"seed": True}, "seed"),
        ({"seed": "42"}, "seed"),
        ({"buffer_metres": -5}, "buffer_metres"),
        ({"buffer_metres": True}, "buffer_metres"),
        ({"output_dir": ""}, "output_dir"),
        ({"output_dir": "data/generated/osm", "audit_tags": "lanes"}, "audit_tags"),
        ({"audit_tags": ["lanes", "lanes"]}, "duplicates"),
        ({"audit_tags": ["lanes", ""]}, "audit_tags"),
    ],
)
def test_invalid_optional_fields_rejected(overrides, match):
    with pytest.raises(ConfigError, match=match):
        validate_config(_minimal_config(**overrides))


def test_absolute_and_escaping_output_dir_rejected():
    with pytest.raises(ConfigError):
        validate_config(_minimal_config(output_dir="C:\\outside\\osm"))
    with pytest.raises(ConfigError):
        validate_config(_minimal_config(output_dir="../outside-osm"))


def test_valid_optional_fields_accepted():
    validate_config(
        _minimal_config(
            tier="L2_corridor",
            seed=7,
            buffer_metres=0,
            output_dir="data/generated/osm",
            source_pbf_path="datasets/external/osm/nepal-latest.osm.pbf",
            audit_tags=["lanes", "maxspeed"],
        )
    )


def test_blank_aoi_id_rejected():
    config = _minimal_config()
    config["study_area"] = {"aoi_id": "  "}
    with pytest.raises(ConfigError, match="aoi_id"):
        validate_config(config)


def test_real_network_config_carries_contract():
    config = load_config("configs/network/network.yaml")
    assert config["study_area"]["aoi_id"] == "kmc_pilot"
    settings = config["osm_extraction"]
    assert settings["tier"] == "L1_valley"
    assert settings["seed"] == 42
    assert settings["output_dir"] == "data/generated/osm"
    assert "lanes" in settings["audit_tags"]
    # Existing cross-config validation must keep passing unmodified.
    validate_all_configs()
