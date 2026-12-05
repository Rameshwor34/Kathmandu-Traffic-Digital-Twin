"""Tests for the network analytics command-line interface."""

from __future__ import annotations

import json

import networkx as nx
import osmnx as ox
import pytest

from traffic_twin.analysis.cli import EXIT_INPUT_ERROR, EXIT_OK, EXIT_OUTPUT_CONFLICT, main


@pytest.fixture()
def graph_path(tmp_path):
    graph = nx.MultiDiGraph()
    graph.graph["crs"] = "epsg:4326"
    graph.add_node(1, x=85.300, y=27.700)
    graph.add_node(2, x=85.301, y=27.701)
    graph.add_edge(1, 2, key=0, osmid=10, highway="primary", length=140.0)
    graph.add_edge(2, 1, key=0, osmid=10, highway="primary", length=140.0)
    path = tmp_path / "graph.graphml"
    ox.save_graphml(graph, filepath=path)
    return path


def test_cli_writes_reports_and_exits_zero(graph_path, tmp_path, capsys) -> None:
    output = tmp_path / "out"
    assert main([str(graph_path), "--output-dir", str(output)]) == EXIT_OK
    assert (output / "network-analytics.json").is_file()
    assert (output / "network-analytics.md").is_file()
    printed = capsys.readouterr().out
    assert "wrote json" in printed
    assert "graph_fingerprint" in printed


def test_cli_supports_section_selection(graph_path, tmp_path) -> None:
    output = tmp_path / "out"
    assert main(
        [str(graph_path), "--output-dir", str(output), "--section", "connectivity"]
    ) == EXIT_OK
    payload = json.loads((output / "network-analytics.json").read_text(encoding="utf-8"))
    assert sorted(payload["sections"]) == ["connectivity"]


def test_cli_refuses_to_overwrite_existing_reports(graph_path, tmp_path, capsys) -> None:
    output = tmp_path / "out"
    main([str(graph_path), "--output-dir", str(output)])
    assert main([str(graph_path), "--output-dir", str(output)]) == EXIT_OUTPUT_CONFLICT
    assert "refusing to overwrite" in capsys.readouterr().err


def test_cli_can_overwrite_when_asked(graph_path, tmp_path) -> None:
    output = tmp_path / "out"
    main([str(graph_path), "--output-dir", str(output)])
    assert main(
        [str(graph_path), "--output-dir", str(output), "--overwrite"]
    ) == EXIT_OK


def test_cli_writes_json_only_on_request(graph_path, tmp_path) -> None:
    output = tmp_path / "out"
    assert main(
        [str(graph_path), "--output-dir", str(output), "--no-markdown"]
    ) == EXIT_OK
    assert [item.name for item in output.iterdir()] == ["network-analytics.json"]


def test_missing_graph_file_exits_with_input_error(tmp_path, capsys) -> None:
    assert main([str(tmp_path / "absent.graphml")]) == EXIT_INPUT_ERROR
    assert "graph file not found" in capsys.readouterr().err


def test_unreadable_graph_exits_with_input_error(tmp_path, capsys) -> None:
    broken = tmp_path / "broken.graphml"
    broken.write_text("not xml at all", encoding="utf-8")
    assert main([str(broken)]) == EXIT_INPUT_ERROR
    assert "could not read GraphML" in capsys.readouterr().err


def test_default_output_directory_sits_beside_the_graph(graph_path) -> None:
    assert main([str(graph_path)]) == EXIT_OK
    assert (graph_path.parent / "reports" / "network-analytics.json").is_file()


def test_custom_stem_is_used(graph_path, tmp_path) -> None:
    output = tmp_path / "out"
    main([str(graph_path), "--output-dir", str(output), "--stem", "custom"])
    assert (output / "custom.json").is_file()
