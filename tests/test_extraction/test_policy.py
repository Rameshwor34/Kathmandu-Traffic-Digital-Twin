"""Tests for extraction configuration and road-selection policy validation."""

from __future__ import annotations

import copy

import pytest

from traffic_twin.config import PROJECT_ROOT, load_config
from traffic_twin.extraction.policy import (
    POLICY_ID,
    PipelineSettings,
    PolicyError,
    REQUIRED_ACCESS_TAGS,
    load_pipeline_settings,
    validate_access_tags,
)

CONFIG_PATH = PROJECT_ROOT / "configs" / "network" / "network.yaml"


@pytest.fixture()
def config() -> dict:
    return copy.deepcopy(load_config(CONFIG_PATH))


# -- the shipped configuration ----------------------------------------------


def test_shipped_configuration_is_accepted(config) -> None:
    settings = load_pipeline_settings(config)
    assert settings.policy.policy_id == POLICY_ID
    assert settings.policy.network_type == "motor_vehicle"
    assert settings.retain_control_nodes is True
    assert settings.preserve_source_identifiers is True
    assert settings.boundary_policy == "truncate_by_edge"


def test_shipped_configuration_preserves_every_required_access_tag(config) -> None:
    preserved = set(config["osm_extraction"]["preserve_access_tags"])
    assert REQUIRED_ACCESS_TAGS <= preserved


def test_policy_dict_is_stable(config) -> None:
    payload = load_pipeline_settings(config).as_dict()
    assert payload["policy_id"] == POLICY_ID
    assert payload["max_extraction_seconds"] == 900
    assert payload["reports_directory"] is None


# -- network type and policy identity ---------------------------------------


def test_unsupported_network_type_is_rejected(config) -> None:
    config["osm_extraction"]["network_type"] = "drive"
    with pytest.raises(PolicyError, match="network_type must be 'motor_vehicle'"):
        load_pipeline_settings(config)


def test_unknown_road_selection_policy_is_rejected(config) -> None:
    config["osm_extraction"]["road_selection_policy"] = "osmnx_default"
    with pytest.raises(PolicyError, match="road_selection_policy must be"):
        load_pipeline_settings(config)


def test_missing_provider_is_rejected(config) -> None:
    config["osm_extraction"]["provider"] = "  "
    with pytest.raises(PolicyError, match="provider must be a non-empty string"):
        load_pipeline_settings(config)


def test_missing_osm_extraction_block_is_rejected(config) -> None:
    del config["osm_extraction"]
    with pytest.raises(PolicyError, match="osm_extraction must be a mapping"):
        load_pipeline_settings(config)


# -- booleans and unsupported combinations ---------------------------------


@pytest.mark.parametrize("key", ["simplify", "retain_all", "truncate_by_edge"])
def test_flags_must_be_booleans(config, key) -> None:
    config["osm_extraction"][key] = "true"
    with pytest.raises(PolicyError, match=f"osm_extraction.{key} must be a boolean"):
        load_pipeline_settings(config)


def test_dropping_unretained_components_is_refused(config) -> None:
    config["osm_extraction"]["retain_all"] = False
    with pytest.raises(PolicyError, match="retain_all must be true"):
        load_pipeline_settings(config)


def test_custom_filter_is_unsupported_until_implemented(config) -> None:
    config["osm_extraction"]["custom_filter"] = '["highway"~"primary"]'
    with pytest.raises(PolicyError, match="custom_filter must be null"):
        load_pipeline_settings(config)


def test_boundary_policy_follows_truncation_flag(config) -> None:
    config["osm_extraction"]["truncate_by_edge"] = False
    assert load_pipeline_settings(config).boundary_policy == "truncate_vertices"


# -- access tags -------------------------------------------------------------


def test_missing_required_access_tag_is_named(config) -> None:
    config["osm_extraction"]["preserve_access_tags"].remove("motorcar")
    with pytest.raises(PolicyError, match="missing required tags: motorcar"):
        load_pipeline_settings(config)


def test_duplicate_access_tags_are_rejected(config) -> None:
    config["osm_extraction"]["preserve_access_tags"].append("access")
    with pytest.raises(PolicyError, match="must not contain duplicates"):
        load_pipeline_settings(config)


def test_empty_access_tag_list_is_rejected(config) -> None:
    config["osm_extraction"]["preserve_access_tags"] = []
    with pytest.raises(PolicyError, match="must not be empty"):
        load_pipeline_settings(config)


def test_blank_access_tag_is_rejected(config) -> None:
    config["osm_extraction"]["preserve_access_tags"].append("  ")
    with pytest.raises(PolicyError, match="non-empty strings"):
        load_pipeline_settings(config)


def test_validate_access_tags_returns_normalized_order() -> None:
    tags = sorted(REQUIRED_ACCESS_TAGS) + ["surface"]
    result = validate_access_tags([f" {tag} " for tag in tags])
    assert result == tuple(tags)


# -- data-quality policies ---------------------------------------------------


@pytest.mark.parametrize(
    "key",
    ["infer_missing_speed", "infer_missing_capacity", "infer_missing_traffic_counts"],
)
def test_inference_is_forbidden(config, key) -> None:
    config["data_quality"][key] = True
    with pytest.raises(PolicyError, match=f"data_quality.{key} must be false"):
        load_pipeline_settings(config)


def test_dropping_source_identifiers_is_refused(config) -> None:
    config["data_quality"]["preserve_source_identifiers"] = False
    with pytest.raises(PolicyError, match="preserve_source_identifiers must be true"):
        load_pipeline_settings(config)


def test_data_quality_block_is_optional(config) -> None:
    del config["data_quality"]
    settings = load_pipeline_settings(config)
    assert settings.preserve_source_identifiers is True


# -- worker and output settings ---------------------------------------------


def test_worker_timeout_defaults_to_the_extraction_budget(config) -> None:
    settings = load_pipeline_settings(config, max_extraction_seconds=900)
    assert settings.worker_timeout_seconds == 900


def test_worker_timeout_cannot_exceed_the_run_budget(config) -> None:
    with pytest.raises(PolicyError, match="must not exceed max_extraction_seconds"):
        load_pipeline_settings(config, max_extraction_seconds=60, worker_timeout_seconds=900)


def test_worker_timeout_must_be_positive(config) -> None:
    with pytest.raises(PolicyError, match="worker_timeout_seconds must be a positive integer"):
        load_pipeline_settings(config, worker_timeout_seconds=0)


def test_run_budget_must_be_positive(config) -> None:
    with pytest.raises(PolicyError, match="max_extraction_seconds must be a positive integer"):
        load_pipeline_settings(config, max_extraction_seconds=0)


@pytest.mark.parametrize("value", ["/absolute/out", "C:/out", "../escape"])
def test_output_directory_must_be_relative_and_contained(config, value) -> None:
    with pytest.raises(PolicyError, match="output_directory"):
        load_pipeline_settings(config, output_directory=value)


def test_output_directory_normalizes_windows_separators(config) -> None:
    settings = load_pipeline_settings(config, output_directory="datasets\\processed\\pilot")
    assert settings.output_directory == "datasets/processed/pilot"


# -- settings invariants -----------------------------------------------------


def test_settings_refuse_disabling_control_node_retention(config) -> None:
    settings = load_pipeline_settings(config)
    with pytest.raises(PolicyError, match="control-node retention is required"):
        PipelineSettings(
            policy=settings.policy,
            max_extraction_seconds=settings.max_extraction_seconds,
            worker_timeout_seconds=settings.worker_timeout_seconds,
            output_directory=None,
            reports_directory=None,
            retain_control_nodes=False,
            preserve_source_identifiers=True,
        )
