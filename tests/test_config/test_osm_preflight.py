import hashlib
import json
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import LineString

from traffic_twin.osm.preflight import (
    render_readiness_markdown,
    run_extraction_preflight,
    write_readiness_reports,
)
from traffic_twin.osm import cli


ROOT = Path(__file__).resolve().parents[2]
PINNED_MD5 = "4f0ff4792fa5af080d25efc65c215ab2"


def _preflight(tmp_path, *, pbf_path=None, boundary_path=None, **kwargs):
    return run_extraction_preflight(
        pbf_path=pbf_path or tmp_path / "missing.osm.pbf",
        boundary_path=boundary_path or tmp_path / "missing-boundary.geojson",
        output_dir=tmp_path / "new-output",
        expected_pbf_md5=kwargs.pop("expected_pbf_md5", PINNED_MD5),
        project_root=ROOT,
        run_id="syntheticrun01",
        generated_at_utc="2026-12-03T00:00:00+00:00",
        **kwargs,
    )


def _check(report, name):
    return next(
        check for check in report["preflight"]["checks"] if check["name"] == name
    )


def test_missing_inputs_cannot_produce_a_success_shaped_report(tmp_path):
    report = _preflight(tmp_path)

    assert report["preflight"]["status"] == "FAIL"
    assert _check(report, "source_pbf_file")["status"] == "FAIL"
    assert _check(report, "boundary_file")["status"] == "FAIL"
    assert report["extraction"]["status"] == "NOT_RUN"
    assert report["graph_qa"]["status"] == "NOT_RUN"
    assert report["validation_status"] == "NOT_RUN"
    assert not (tmp_path / "new-output").exists()


def test_pbf_checksum_mismatch_is_explicit_and_no_extraction_occurs(tmp_path):
    pbf = tmp_path / "synthetic.osm.pbf"
    pbf.write_bytes(b"synthetic fixture bytes only")
    report = _preflight(
        tmp_path,
        pbf_path=pbf,
        expected_pbf_md5="0" * 32,
    )

    assert _check(report, "source_pbf_file")["status"] == "PASS"
    checksum = _check(report, "source_pbf_checksum")
    assert checksum["status"] == "FAIL"
    assert checksum["actual"] == hashlib.md5(
        pbf.read_bytes(), usedforsecurity=False
    ).hexdigest()
    assert report["extraction"]["status"] == "NOT_RUN"
    assert report["validation_status"] == "NOT_RUN"


def test_invalid_pbf_pin_fails_without_raising_or_claiming_match(tmp_path):
    report = _preflight(tmp_path, expected_pbf_md5="not-a-pin")

    assert _check(report, "source_pbf_pin")["status"] == "FAIL"
    assert report["source_provenance"]["pbf"]["checksum"]["expected"] is None
    assert report["preflight"]["status"] == "FAIL"
    assert report["validation_status"] == "NOT_RUN"


def test_boundary_with_matching_feature_but_null_geometry_fails_explicitly(
    tmp_path,
):
    boundary = tmp_path / "null-geometry.geojson"
    boundary.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "DISTRICT": "KATHMANDU",
                            "GaPa_NaPa": "Kathmandu",
                        },
                        "geometry": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    report = _preflight(tmp_path, boundary_path=boundary)

    assert _check(report, "boundary_geometry")["status"] == "FAIL"
    assert report["preflight"]["status"] == "FAIL"
    assert report["validation_status"] == "NOT_RUN"


@pytest.mark.parametrize("minimum", [-1, True, 1.5])
def test_minimum_free_space_must_be_a_non_negative_integer(tmp_path, minimum):
    with pytest.raises(ValueError, match="minimum_free_bytes"):
        _preflight(tmp_path, minimum_free_bytes=minimum)


def test_staging_collision_blocks_destination_readiness(tmp_path):
    output = tmp_path / "new-output"
    staging = tmp_path / ".new-output.staging-abandoned"
    staging.mkdir()

    report = run_extraction_preflight(
        pbf_path=tmp_path / "missing.osm.pbf",
        boundary_path=tmp_path / "missing-boundary.geojson",
        output_dir=output,
        expected_pbf_md5=PINNED_MD5,
        project_root=ROOT,
        run_id="syntheticrun02",
        generated_at_utc="2026-12-03T00:00:00+00:00",
    )

    destination_check = _check(report, "extraction_destination")
    assert destination_check["status"] == "FAIL"
    assert destination_check["staging_collisions"] == [
        "<external>/.new-output.staging-abandoned"
    ]
    assert staging.is_dir()


def test_reports_are_serializable_deterministic_and_never_overwritten(tmp_path):
    report = _preflight(tmp_path)
    json_path = tmp_path / "reports" / "preflight.json"
    markdown_path = tmp_path / "reports" / "preflight.md"

    written = write_readiness_reports(
        report,
        json_path=json_path,
        markdown_path=markdown_path,
    )

    assert written == (json_path, markdown_path)
    stored = json.loads(json_path.read_text(encoding="utf-8"))
    assert stored["extraction"]["status"] == "NOT_RUN"
    assert stored["graph_qa"]["status"] == "NOT_RUN"
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "Extraction: **NOT_RUN**" in markdown
    assert "Graph QA: **NOT_RUN**" in markdown
    assert "No extraction was run. Graph QA was not run." in markdown
    assert render_readiness_markdown(report) == markdown

    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        write_readiness_reports(
            report,
            json_path=json_path,
            markdown_path=tmp_path / "reports" / "second.md",
        )
    assert json.loads(json_path.read_text(encoding="utf-8")) == report


def test_report_rejects_non_finite_json_values(tmp_path):
    report = _preflight(tmp_path)
    report["unexpected"] = float("nan")

    with pytest.raises(ValueError, match="Out of range float"):
        write_readiness_reports(
            report,
            json_path=tmp_path / "bad.json",
            markdown_path=tmp_path / "bad.md",
        )
    assert not (tmp_path / "bad.json").exists()


def test_cli_keeps_extraction_not_run_when_qa_is_given_an_existing_graph(
    tmp_path, monkeypatch, capsys
):
    preflight_report = {
        "preflight": {"status": "WARNING"},
        "extraction": {"status": "NOT_RUN"},
        "graph_qa": {"status": "NOT_RUN", "results": None},
        "validation_status": "NOT_RUN",
    }
    captured = {}
    monkeypatch.setattr(
        cli,
        "run_extraction_preflight",
        lambda **_: preflight_report,
    )
    monkeypatch.setattr(
        cli,
        "_read_study_area",
        lambda _: ("synthetic-polygon", "EPSG:4326", "EPSG:4326", True),
    )
    monkeypatch.setattr(
        cli,
        "_load_graph",
        lambda _: ("synthetic-graph", 123, "a" * 64),
    )
    def analyze_synthetic_graph(graph, **options):
        assert graph == "synthetic-graph"
        assert options["study_area"] == "synthetic-polygon"
        return {"validation_status": "PASS"}

    monkeypatch.setattr(cli, "analyze_road_graph", analyze_synthetic_graph)

    def write_reports(report, *, json_path, markdown_path):
        captured["report"] = report
        return json_path, markdown_path

    monkeypatch.setattr(cli, "write_readiness_reports", write_reports)
    result = cli.main(
        [
            "--pbf",
            str(tmp_path / "source.pbf"),
            "--boundary",
            str(tmp_path / "boundary.geojson"),
            "--expected-pbf-md5",
            PINNED_MD5,
            "--output-dir",
            str(tmp_path / "new-output"),
            "--reports-dir",
            str(tmp_path / "reports"),
            "--graphml",
            str(tmp_path / "existing.graphml"),
        ]
    )

    assert result == 0
    assert captured["report"]["extraction"]["status"] == "NOT_RUN"
    assert captured["report"]["graph_qa"]["status"] == "PASS"
    assert captured["report"]["graph_qa"]["input_size_bytes"] == 123
    assert captured["report"]["validation_status"] == "NOT_RUN"
    assert '"extraction_status": "NOT_RUN"' in capsys.readouterr().out


def test_markdown_renders_graph_qa_findings_when_qa_was_run(tmp_path):
    report = _preflight(tmp_path)
    report["graph_qa"] = {
        "status": "WARNING",
        "input_file": "synthetic.graphml",
        "input_size_bytes": 64,
        "input_sha256": "b" * 64,
        "results": {
            "graph": {"node_count": 2, "edge_count": 1, "crs": "EPSG:4326"},
            "integrity": {"status": "PASS"},
            "spatial": {
                "status": "WARNING",
                "outside_area_edge_count": 1,
                "boundary_crossing_edge_count": 0,
            },
            "connectivity": {
                "status": "WARNING",
                "weak_components": {"count": 2},
            },
            "attributes": {"status": "PASS"},
            "access_policy": {
                "status": "PASS",
                "derived_policy_membership_counts": {"included": 1},
                "routing_eligibility_triage_counts": {
                    "unknown_or_review_required": 1
                },
            },
            "errors": [],
            "warnings": [
                {
                    "code": "edges_outside_study_area",
                    "message": "An edge is outside.",
                    "affected_count": 1,
                }
            ],
        },
    }

    markdown = render_readiness_markdown(report)

    assert "No extraction was run. Graph QA status: `WARNING`." in markdown
    assert "2 nodes, 1 edges" in markdown
    assert "`edges_outside_study_area`" in markdown


def test_cli_study_area_reader_accepts_synthetic_configured_feature(tmp_path):
    boundary_path = tmp_path / "synthetic-boundary.geojson"
    boundary_path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "aoi_id": "valley",
                            "DISTRICT": "KATHMANDU",
                            "GaPa_NaPa": "Kathmandu",
                        },
                        "geometry": {
                            "type": "Polygon",
                            "coordinates": [
                                [[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    area, boundary_crs, expected_crs, truncate_by_edge = cli._read_study_area(
        boundary_path
    )

    assert area.geom_type == "Polygon"
    assert area.bounds == (0.0, 0.0, 1.0, 1.0)
    assert boundary_crs.to_epsg() == 4326
    assert expected_crs == "EPSG:4326"
    assert truncate_by_edge is True


def test_cli_loads_synthetic_graphml_and_records_its_checksum(tmp_path):
    import osmnx as ox

    graphml_path = tmp_path / "synthetic.graphml"
    graph = nx.MultiDiGraph(crs="EPSG:4326", name="synthetic")
    graph.add_node(1, osmid=1, x=85.3, y=27.7)
    graph.add_node(2, osmid=2, x=85.31, y=27.7)
    graph.add_edge(
        1,
        2,
        key=0,
        osmid=100,
        highway="residential",
        length=100.0,
        oneway=False,
        geometry=LineString([(85.3, 27.7), (85.31, 27.7)]),
    )
    ox.save_graphml(graph, filepath=graphml_path)
    expected_hash = hashlib.sha256(graphml_path.read_bytes()).hexdigest()

    loaded, size, digest = cli._load_graph(graphml_path)

    assert isinstance(loaded, nx.MultiDiGraph)
    assert loaded.number_of_nodes() == 2
    assert loaded.number_of_edges() == 1
    assert size == graphml_path.stat().st_size
    assert digest == expected_hash


def _synthetic_boundary(tmp_path):
    """Build a small municipal polygon with matching config and manifest."""
    import geopandas as gpd
    from shapely.geometry import box

    path = tmp_path / "synthetic-boundary.geojson"
    frame = gpd.GeoDataFrame(
        {"DISTRICT": ["KATHMANDU"], "GaPa_NaPa": ["Kathmandu"]},
        geometry=[box(85.30, 27.69, 85.32, 27.71)],
        crs="EPSG:4326",
    )
    frame.to_file(path, driver="GeoJSON")
    area_km2 = float(frame.to_crs("EPSG:32645").geometry.area.iloc[0] / 1_000_000)
    config = {
        "study_area": {
            "name": "Synthetic municipal pilot",
            "boundary": {
                "path": "synthetic-boundary.geojson",
                "feature_filter": {
                    "DISTRICT": "KATHMANDU",
                    "GaPa_NaPa": "Kathmandu",
                },
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "geometry_crs": "EPSG:4326",
                "area_km2_epsg32645": area_km2,
                "osm_relation_id_name_crosscheck": 12394677,
            },
        }
    }
    metadata = {
        "dataset": {"represents_full_kathmandu_valley": False},
        "source": {"bytes": path.stat().st_size},
        "geometry": {"area_km2": area_km2},
        "cross_check": {"openstreetmap_relation_id": 12394677},
    }
    return path, config, metadata


def test_boundary_check_passes_for_valid_synthetic_municipal_polygon(tmp_path):
    from traffic_twin.osm.preflight import _check_boundary

    path, config, metadata = _synthetic_boundary(tmp_path)
    details, checks = _check_boundary(path, config, metadata)

    statuses = {check["name"]: check["status"] for check in checks}
    assert statuses["boundary_file"] == "PASS"
    assert statuses["boundary_checksum"] == "PASS"
    assert statuses["boundary_geometry"] == "PASS"
    assert statuses["boundary_crs"] == "PASS"
    assert statuses["boundary_area"] == "PASS"
    assert statuses["study_area_metadata"] == "PASS"
    assert details["geometry_type"] == "Polygon"
    assert details["area_km2_epsg32645"] is not None


def test_boundary_checksum_mismatch_and_missing_pin_are_distinct(tmp_path):
    from traffic_twin.osm.preflight import _check_boundary

    path, config, metadata = _synthetic_boundary(tmp_path)
    boundary_settings = config["study_area"]["boundary"]
    boundary_settings["sha256"] = "0" * 64
    _, checks = _check_boundary(path, config, metadata)
    mismatch = next(
        check for check in checks if check["name"] == "boundary_checksum"
    )
    assert mismatch["status"] == "FAIL"
    assert "does not match" in mismatch["message"]

    boundary_settings.pop("sha256")
    _, checks = _check_boundary(path, config, metadata)
    unconfigured = next(
        check for check in checks if check["name"] == "boundary_checksum"
    )
    assert unconfigured["status"] == "FAIL"
    assert "No usable boundary SHA-256 pin is configured" in unconfigured[
        "message"
    ]
    assert unconfigured["expected"] is None


def test_boundary_with_wrong_declared_crs_fails(tmp_path):
    from traffic_twin.osm.preflight import _check_boundary

    path, config, metadata = _synthetic_boundary(tmp_path)
    config["study_area"]["boundary"]["geometry_crs"] = "EPSG:32645"
    _, checks = _check_boundary(path, config, metadata)
    crs_check = next(check for check in checks if check["name"] == "boundary_crs")

    assert crs_check["status"] == "FAIL"


def test_empty_pbf_fails_even_with_a_matching_empty_md5(tmp_path):
    pbf = tmp_path / "empty.osm.pbf"
    pbf.write_bytes(b"")
    report = _preflight(
        tmp_path,
        pbf_path=pbf,
        expected_pbf_md5=hashlib.md5(b"", usedforsecurity=False).hexdigest(),
    )

    assert _check(report, "source_pbf_file")["status"] == "FAIL"
    assert _check(report, "source_pbf_file")["size_bytes"] == 0
    assert report["source_provenance"]["pbf"]["size_bytes"] == 0
    assert report["preflight"]["status"] == "FAIL"


def test_matching_pinned_checksum_is_recorded_as_verified(tmp_path):
    pbf = tmp_path / "synthetic.osm.pbf"
    pbf.write_bytes(b"pinned synthetic payload")
    digest = hashlib.md5(pbf.read_bytes(), usedforsecurity=False).hexdigest()

    report = _preflight(tmp_path, pbf_path=pbf, expected_pbf_md5=digest)

    checksum = _check(report, "source_pbf_checksum")
    assert checksum["status"] == "PASS"
    assert checksum["actual"] == digest
    assert checksum["sha256"] == hashlib.sha256(pbf.read_bytes()).hexdigest()
    assert _check(report, "source_pbf_pin")["status"] == "PASS"


def test_report_distinguishes_hashing_from_parsing_and_extraction(tmp_path):
    pbf = tmp_path / "synthetic.osm.pbf"
    pbf.write_bytes(b"payload")

    report = _preflight(tmp_path, pbf_path=pbf)

    assert report["operations"] == {
        "preflight_executed": True,
        "pbf_hashed": True,
        "pbf_parsed": False,
        "extraction_executed": False,
        "graph_qa_executed": False,
    }
    assert report["extraction"]["status"] == "NOT_RUN"
    assert report["extraction"]["outputs"] == []


def test_insufficient_declared_disk_space_fails(tmp_path):
    report = _preflight(tmp_path, minimum_free_bytes=10**18)

    assert _check(report, "available_disk_space")["status"] == "FAIL"
    assert report["preflight"]["status"] == "FAIL"


def test_declared_minimum_disk_space_can_pass_without_a_footprint_guess(
    tmp_path,
):
    report = _preflight(tmp_path, minimum_free_bytes=0)
    disk = _check(report, "available_disk_space")

    assert disk["status"] == "PASS"
    assert disk["required_footprint_estimate"] == "NOT_AVAILABLE"
    assert disk["available_bytes"] is not None


def test_configuration_fields_and_crs_are_validated_independently():
    from traffic_twin.osm.preflight import _check_configuration_details

    valid = {
        "study_area": {
            "name": "Synthetic",
            "boundary": {
                "path": "boundary.geojson",
                "sha256": "0" * 64,
                "geometry_crs": "EPSG:4326",
                "area_km2_epsg32645": 1.0,
            },
        },
        "coordinate_reference_systems": {
            "geographic": "EPSG:4326",
            "projected": "EPSG:32645",
        },
        "osm_extraction": {
            "road_selection_policy": "kathmandu_mixed_motor_vehicle_v1"
        },
    }
    statuses = {
        check["name"]: check["status"]
        for check in _check_configuration_details(valid)
    }
    assert statuses["configuration_fields"] == "PASS"
    assert statuses["configuration_crs"] == "PASS"

    broken = {
        "coordinate_reference_systems": {
            "geographic": "not-a-real-crs",
            "projected": "EPSG:4326",
        }
    }
    checks = {
        check["name"]: check for check in _check_configuration_details(broken)
    }
    assert checks["configuration_fields"]["status"] == "FAIL"
    assert "study_area.name" in checks["configuration_fields"]["missing"]
    assert checks["configuration_crs"]["status"] == "FAIL"
    assert sorted(checks["configuration_crs"]["invalid"]) == [
        "geographic",
        "projected",
    ]


def test_report_write_leaves_no_staging_files(tmp_path):
    report = _preflight(tmp_path)
    directory = tmp_path / "reports"

    write_readiness_reports(
        report,
        json_path=directory / "preflight.json",
        markdown_path=directory / "preflight.md",
    )

    assert sorted(path.name for path in directory.iterdir()) == [
        "preflight.json",
        "preflight.md",
    ]


def _cli_arguments(tmp_path, *extra):
    return [
        "--pbf",
        str(tmp_path / "source.pbf"),
        "--boundary",
        str(tmp_path / "boundary.geojson"),
        "--expected-pbf-md5",
        PINNED_MD5,
        "--output-dir",
        str(tmp_path / "new-output"),
        "--reports-dir",
        str(tmp_path / "reports"),
        *extra,
    ]


def _report_with_status(preflight_status, graph_qa_status="NOT_RUN"):
    return {
        "preflight": {"status": preflight_status},
        "extraction": {"status": "NOT_RUN"},
        "graph_qa": {"status": graph_qa_status, "results": None},
        "validation_status": "NOT_RUN",
        "operations": {
            "preflight_executed": True,
            "pbf_hashed": False,
            "pbf_parsed": False,
            "extraction_executed": False,
            "graph_qa_executed": graph_qa_status != "NOT_RUN",
        },
    }


def test_cli_returns_two_when_preflight_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(
        cli,
        "run_extraction_preflight",
        lambda **_: _report_with_status("FAIL"),
    )
    monkeypatch.setattr(
        cli,
        "write_readiness_reports",
        lambda report, *, json_path, markdown_path: (json_path, markdown_path),
    )

    assert cli.main(_cli_arguments(tmp_path)) == 2


def test_cli_returns_three_when_the_supplied_graph_fails_qa(
    tmp_path, monkeypatch, capsys
):
    captured = {}
    monkeypatch.setattr(
        cli,
        "run_extraction_preflight",
        lambda **_: _report_with_status("WARNING"),
    )
    monkeypatch.setattr(
        cli,
        "_read_study_area",
        lambda _: ("synthetic-polygon", "EPSG:4326", "EPSG:4326", True),
    )
    monkeypatch.setattr(
        cli, "_load_graph", lambda _: ("synthetic-graph", 10, "c" * 64)
    )
    monkeypatch.setattr(
        cli,
        "analyze_road_graph",
        lambda graph, **_: {"validation_status": "FAIL"},
    )

    def write_reports(report, *, json_path, markdown_path):
        captured["operations"] = report["operations"]
        return json_path, markdown_path

    monkeypatch.setattr(cli, "write_readiness_reports", write_reports)

    exit_code = cli.main(
        _cli_arguments(tmp_path, "--graphml", str(tmp_path / "existing.graphml"))
    )

    assert exit_code == 3
    assert captured["operations"]["graph_qa_executed"] is True
    assert captured["operations"]["extraction_executed"] is False
    assert '"graph_qa_executed": true' in capsys.readouterr().out


def test_cli_rejects_invalid_arguments_with_argument_parser_errors(
    tmp_path,
):
    with pytest.raises(SystemExit) as missing:
        cli.main([])
    assert missing.value.code == 2

    with pytest.raises(SystemExit) as bad_integer:
        cli.main(_cli_arguments(tmp_path, "--minimum-free-bytes", "not-an-int"))
    assert bad_integer.value.code == 2
