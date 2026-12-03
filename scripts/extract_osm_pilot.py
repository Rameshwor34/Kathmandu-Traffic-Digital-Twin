"""Download one pinned administrative boundary and build an OSM graph pilot.

Outputs are written under datasets/external/osm and are intentionally ignored
by Git. The script makes one OSMnx extraction call and does not retry manually.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# Make the project package importable when this script is executed directly.
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import networkx as nx
import osmnx as ox
import osmium
import pyproj
import shapely
from shapely import wkt
from shapely.errors import GEOSException
from traffic_twin.config import load_config
from traffic_twin.network import evaluate_road_tags
from pyproj import Transformer
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from shapely import transform as shapely_transform


BOUNDARY_URL = "https://localboundries.oknp.org/data/local-level/bagmati.geojson"
BOUNDARY_SHA256 = "f09aff92d41f0f0038136c30750722b054621a79e5519235699ee5add57c20ec"
BOUNDARY_PATH = ROOT / "datasets/external/boundaries/bagmati.geojson"
OUTPUT_DIR = ROOT / "datasets/external/osm/kathmandu-metropolitan-pilot"
PBF_PATH = OUTPUT_DIR / "nepal-latest.osm.pbf"
PBF_MD5 = "4f0ff4792fa5af080d25efc65c215ab2"
PBF_URL = "https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf"
PILOT_NAME = "Kathmandu Metropolitan City (municipal pilot; not the full Kathmandu Valley)"
OSM_RELATION_ID = 12394677
MAX_BOUNDARY_BYTES = 5_000_000
MAX_EXTRACTION_SECONDS = 900
RUN_MARKER_NAME = ".traffic-twin-run-id"

POLICY_GRAPH_TAGS = (
    "traffic_twin_policy_id",
    "traffic_twin_included_in_general_road_graph",
    "traffic_twin_is_area_feature",
    "traffic_twin_effective_access_key",
    "traffic_twin_effective_access_value",
    "traffic_twin_effective_access_status",
    "traffic_twin_routing_access_status",
    "traffic_twin_routing_scope",
    "traffic_twin_vehicle_specific_access_json",
    "traffic_twin_conditional_access_json",
)


class PilotExtractionError(RuntimeError):
    """Raised when the pinned pilot boundary or graph output is invalid."""

    def __init__(
        self,
        message: str,
        *,
        diagnostics: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.diagnostics = diagnostics or {}


def _load_network_settings(config_path: Path | None = None) -> dict[str, Any]:
    """Load and validate the authoritative OSM extraction settings."""
    config_path = config_path or ROOT / "configs/network/network.yaml"
    try:
        config = load_config(config_path, project_root=ROOT)
    except (ValueError, OSError) as exc:
        raise PilotExtractionError(f"could not load network configuration: {exc}") from exc

    settings = config.get("osm_extraction")
    if not isinstance(settings, dict):
        raise PilotExtractionError("network config must contain an osm_extraction mapping")

    network_type = settings.get("network_type")
    if not isinstance(network_type, str) or not network_type.strip():
        raise PilotExtractionError("osm_extraction.network_type must be a non-empty string")

    for key in ("simplify", "retain_all", "truncate_by_edge"):
        if not isinstance(settings.get(key), bool):
            raise PilotExtractionError(f"osm_extraction.{key} must be a boolean")

    return settings


def _truncate_pilot_graph(
    graph: nx.MultiDiGraph,
    polygon: Polygon | MultiPolygon,
    *,
    settings: dict[str, Any] | None = None,
) -> nx.MultiDiGraph:
    """Apply the configured boundary policy to the pilot graph."""
    active_settings = settings if settings is not None else _load_network_settings()
    return ox.truncate.truncate_graph_polygon(
        graph,
        polygon,
        truncate_by_edge=active_settings["truncate_by_edge"],
    )


def _download_boundary(path: Path = BOUNDARY_PATH) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    request = Request(BOUNDARY_URL, headers={"User-Agent": "KathmanduTrafficDigitalTwin/0.1 (research)"})
    try:
        with urlopen(request, timeout=30) as response:
            raw = response.read(MAX_BOUNDARY_BYTES + 1)
    except OSError as exc:
        raise PilotExtractionError(f"could not download boundary: {exc}") from exc
    if len(raw) > MAX_BOUNDARY_BYTES:
        raise PilotExtractionError("boundary download exceeded the 5 MB safety limit")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != BOUNDARY_SHA256:
        raise PilotExtractionError(
            f"boundary checksum changed (expected {BOUNDARY_SHA256}, got {digest}); review source and update the pin"
        )
    path.write_bytes(raw)
    return digest


def _load_pilot_polygon(
    path: Path = BOUNDARY_PATH,
    *,
    snapshot_path: Path | None = None,
) -> tuple[Polygon | MultiPolygon, float, str]:
    if not path.is_file():
        _download_boundary(path)
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != BOUNDARY_SHA256:
        raise PilotExtractionError(
            f"boundary file checksum mismatch (expected {BOUNDARY_SHA256}, got {digest})"
        )
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotExtractionError(f"invalid boundary GeoJSON: {exc}") from exc
    polygon = _select_pilot_polygon(data)
    if not isinstance(polygon, (Polygon, MultiPolygon)) or polygon.is_empty or not polygon.is_valid:
        raise PilotExtractionError("Kathmandu boundary must be a valid, non-empty polygon")
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    area_km2 = shapely_transform(polygon, to_utm, interleaved=False).area / 1_000_000
    if not 45 <= area_km2 <= 55:
        raise PilotExtractionError(f"Kathmandu pilot area outside expected review range: {area_km2:.3f} km²")
    if snapshot_path is not None:
        snapshot_path.write_bytes(raw)
    return polygon, area_km2, digest


def _select_pilot_polygon(data: dict[str, Any]) -> Polygon | MultiPolygon:
    matches = [
        feature
        for feature in data.get("features", [])
        if feature.get("properties", {}).get("DISTRICT") == "KATHMANDU"
        and feature.get("properties", {}).get("GaPa_NaPa") == "Kathmandu"
    ]
    if len(matches) != 1:
        raise PilotExtractionError(f"expected one Kathmandu municipality feature, found {len(matches)}")
    try:
        polygon = shape(matches[0].get("geometry"))
    except (TypeError, ValueError, GEOSException) as exc:
        raise PilotExtractionError(f"invalid municipality geometry: {exc}") from exc
    if not isinstance(polygon, (Polygon, MultiPolygon)) or polygon.is_empty or not polygon.is_valid:
        raise PilotExtractionError("Kathmandu boundary must be a valid, non-empty polygon")
    return polygon


def _graph_summary(graph: nx.MultiDiGraph) -> dict[str, Any]:
    components = list(nx.weakly_connected_components(graph))
    largest = max((len(component) for component in components), default=0)
    edges = list(graph.edges(data=True))
    signal_node_ids = sorted(
        str(node_id)
        for node_id, data in graph.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    )
    return {
        "node_count": graph.number_of_nodes(),
        "directed_edge_count": graph.number_of_edges(),
        "weak_component_count": len(components),
        "largest_weak_component_nodes": largest,
        "largest_weak_component_fraction": largest / graph.number_of_nodes() if graph.number_of_nodes() else 0,
        "edge_length_km_sum_directed": sum(float(data.get("length", 0)) for _, _, data in edges) / 1000,
        "edges_with_maxspeed_tag": sum("maxspeed" in data for _, _, data in edges),
        "edges_with_lanes_tag": sum("lanes" in data for _, _, data in edges),
        "edges_with_geometry": sum("geometry" in data for _, _, data in edges),
        "edges_with_policy_annotation": sum(
            "traffic_twin_policy_id" in data for _, _, data in edges
        ),
        "edges_with_access_restriction": sum(
            data.get("traffic_twin_effective_access_status")
            in {"restricted", "conditional", "review"}
            for _, _, data in edges
        ),
        "traffic_signal_node_count": len(signal_node_ids),
        "traffic_signal_node_ids": signal_node_ids,
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_snapshot(path: Path) -> tuple[str, str]:
    if not path.is_file():
        raise PilotExtractionError(
            f"snapshot PBF not found at {path}; download it from {PBF_URL}"
        )
    md5_digest = hashlib.md5()
    sha256_digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            md5_digest.update(chunk)
            sha256_digest.update(chunk)
    snapshot_md5 = md5_digest.hexdigest()
    if snapshot_md5 != PBF_MD5:
        raise PilotExtractionError(
            f"snapshot PBF MD5 mismatch (expected {PBF_MD5}, got {snapshot_md5}); do not use an unpinned snapshot"
        )
    return snapshot_md5, sha256_digest.hexdigest()


def _inspect_way_geometry(
    way: Any,
) -> tuple[
    list[tuple[float, float]],
    list[int],
    int,
    int,
    int,
    str | None,
    LineString | None,
]:
    points: list[tuple[float, float]] = []
    refs: list[int] = []
    missing_count = 0
    invalid_coordinate_count = 0
    reference_count = 0

    for ref in way.nodes:
        reference_count += 1
        location = ref.location
        if not location.valid():
            missing_count += 1
            continue

        point = (location.lon, location.lat)
        if (
            not math.isfinite(point[0])
            or not math.isfinite(point[1])
            or not -180 <= point[0] <= 180
            or not -90 <= point[1] <= 90
        ):
            invalid_coordinate_count += 1
            continue
        points.append(point)
        refs.append(ref.ref)

    if missing_count or invalid_coordinate_count:
        return (
            [],
            [],
            reference_count,
            missing_count,
            invalid_coordinate_count,
            "incomplete_locations",
            None,
        )
    if len(points) < 2:
        return (
            points,
            refs,
            reference_count,
            0,
            0,
            "invalid_geometry",
            None,
        )

    try:
        line = LineString(points)
    except (TypeError, ValueError, GEOSException):
        return points, refs, reference_count, 0, 0, "invalid_geometry", None

    if line.is_empty or not line.is_valid or line.length == 0:
        return points, refs, reference_count, 0, 0, "invalid_geometry", None

    return points, refs, reference_count, 0, 0, None, line


def _assert_complete_way_geometry(diagnostics: dict[str, Any]) -> None:
    blocking_keys = (
        "missing_node_reference_count",
        "ways_affected_by_missing_locations",
        "ways_skipped_missing_locations",
        "invalid_node_coordinate_count",
        "ways_affected_by_invalid_coordinates",
        "invalid_geometry_count",
        "ways_skipped_invalid_geometry",
    )
    if any(diagnostics.get(key, 0) for key in blocking_keys):
        raise PilotExtractionError(
            "OSM way geometry is incomplete; authoritative extraction "
            f"aborted: {diagnostics}",
            diagnostics=diagnostics,
        )


def _build_pilot_xml(
    pbf_path: Path,
    polygon: Polygon | MultiPolygon,
    xml_path: Path,
    *,
    index_path: Path | None = None,
) -> dict[str, Any]:
    """Build XML after globally indexing valid source-node locations.

    The worker supplies a disk-backed index path; direct callers use the
    in-memory implementation.
    """
    node_locations: dict[int, tuple[float, float]] = {}
    selected_ways: dict[int, tuple[list[int], dict[str, str]]] = {}
    signal_nodes: dict[int, tuple[float, float, dict[str, str]]] = {}
    missing_node_reference_count = 0
    ways_affected_by_missing_locations = 0
    ways_skipped_missing_locations = 0
    invalid_node_coordinate_count = 0
    ways_affected_by_invalid_coordinates = 0
    invalid_geometry_count = 0
    ways_skipped_invalid_geometry = 0
    ways_without_indexed_locations = 0
    incomplete_way_count = 0
    incomplete_way_details: list[dict[str, int]] = []
    invalid_geometry_way_ids: list[int] = []
    diagnostic_way_limit = 20

    map_type = (
        "sparse_mem_array"
        if index_path is None
        else f"sparse_file_array,{index_path}"
    )
    if index_path is not None and index_path.exists():
        raise PilotExtractionError(
            f"OSM node-location index file already exists: {index_path}"
        )
    index = osmium.index.create_map(map_type)
    min_lon, min_lat, max_lon, max_lat = polygon.bounds

    class NodeIndexHandler(osmium.SimpleHandler):
        def node(self, node: Any) -> None:
            location = node.location
            if not location.valid():
                return
            lon, lat = location.lon, location.lat
            index.set(node.id, location)
            if (
                not math.isfinite(lon)
                or not math.isfinite(lat)
                or not -180 <= lon <= 180
                or not -90 <= lat <= 90
                or not min_lon <= lon <= max_lon
                or not min_lat <= lat <= max_lat
            ):
                return
            if not polygon.covers(Point(lon, lat)):
                return
            tags = dict(node.tags)
            if tags.get("highway") == "traffic_signals":
                signal_nodes[node.id] = (
                    lon,
                    lat,
                    tags,
                )

    reader = osmium.io.Reader(str(pbf_path))
    osmium.apply(reader, NodeIndexHandler())
    reader.close()

    class PilotHandler(osmium.SimpleHandler):
        def way(self, way: Any) -> None:
            nonlocal missing_node_reference_count
            nonlocal ways_affected_by_missing_locations
            nonlocal ways_skipped_missing_locations
            nonlocal invalid_node_coordinate_count
            nonlocal ways_affected_by_invalid_coordinates
            nonlocal invalid_geometry_count
            nonlocal ways_skipped_invalid_geometry
            nonlocal ways_without_indexed_locations
            nonlocal incomplete_way_count

            if "highway" not in way.tags:
                return
            (
                points,
                refs,
                reference_count,
                missing_count,
                invalid_count,
                skip_reason,
                line,
            ) = _inspect_way_geometry(way)
            resolved_count = reference_count - missing_count - invalid_count
            if skip_reason == "incomplete_locations":
                incomplete_way_count += 1
                if resolved_count == 0:
                    ways_without_indexed_locations += 1
                if missing_count:
                    missing_node_reference_count += missing_count
                    ways_affected_by_missing_locations += 1
                    ways_skipped_missing_locations += 1
                if invalid_count:
                    invalid_node_coordinate_count += invalid_count
                    ways_affected_by_invalid_coordinates += 1
                if len(incomplete_way_details) < diagnostic_way_limit:
                    incomplete_way_details.append(
                        {
                            "way_id": way.id,
                            "reference_count": reference_count,
                            "resolved_reference_count": resolved_count,
                            "missing_reference_count": missing_count,
                            "invalid_coordinate_reference_count": invalid_count,
                        }
                    )
                return
            if skip_reason == "invalid_geometry" or line is None:
                invalid_geometry_count += 1
                ways_skipped_invalid_geometry += 1
                if len(invalid_geometry_way_ids) < diagnostic_way_limit:
                    invalid_geometry_way_ids.append(way.id)
                return

            if skip_reason is not None:
                raise PilotExtractionError(
                    f"unexpected way geometry result for OSM way {way.id}: "
                    f"{skip_reason}"
                )

            if polygon.covers(Point(points[0])) or polygon.covers(Point(points[-1])):
                selected_ways[way.id] = (refs, dict(way.tags))
            elif polygon.intersects(line):
                selected_ways[way.id] = (refs, dict(way.tags))
            else:
                return

            for ref, point in zip(way.nodes, points):
                node_locations[ref.ref] = point

    locations = osmium.NodeLocationsForWays(index)
    # Keep errors visible to the handler so it can count every incomplete way.
    locations.ignore_errors()
    reader = osmium.io.Reader(str(pbf_path))
    osmium.apply(reader, locations, PilotHandler())
    reader.close()

    geometry_diagnostics: dict[str, Any] = {
        "missing_node_reference_count": missing_node_reference_count,
        "ways_affected_by_missing_locations": ways_affected_by_missing_locations,
        "ways_skipped_missing_locations": ways_skipped_missing_locations,
        "invalid_node_coordinate_count": invalid_node_coordinate_count,
        "ways_affected_by_invalid_coordinates": (
            ways_affected_by_invalid_coordinates
        ),
        "invalid_geometry_count": invalid_geometry_count,
        "ways_skipped_invalid_geometry": ways_skipped_invalid_geometry,
        "ways_without_indexed_locations": ways_without_indexed_locations,
        "incomplete_way_count": incomplete_way_count,
        "incomplete_way_details": incomplete_way_details,
        "incomplete_way_details_truncated": incomplete_way_count
        > len(incomplete_way_details),
        "invalid_geometry_way_ids": invalid_geometry_way_ids,
        "invalid_geometry_way_ids_truncated": (
            invalid_geometry_count > len(invalid_geometry_way_ids)
        ),
    }
    _assert_complete_way_geometry(geometry_diagnostics)

    root = ET.Element("osm", version="0.6", generator="KathmanduTrafficDigitalTwin")
    included_nodes = set(signal_nodes)
    for refs, _ in selected_ways.values():
        included_nodes.update(refs)
    for node_id in included_nodes:
        location = signal_nodes.get(node_id)
        if location is not None:
            lon, lat, tags = location
        else:
            node_location = node_locations.get(node_id)
            if node_location is None:
                continue
            lon, lat = node_location
            tags = {}
        node = ET.SubElement(
            root,
            "node",
            id=str(node_id),
            lat=f"{lat:.7f}",
            lon=f"{lon:.7f}",
            version="1",
        )
        for key, value in tags.items():
            ET.SubElement(node, "tag", k=str(key), v=str(value))

    for way_id, (refs, tags) in selected_ways.items():
        way = ET.SubElement(root, "way", id=str(way_id), version="1")
        for ref in refs:
            ET.SubElement(way, "nd", ref=str(ref))
        for key, value in tags.items():
            ET.SubElement(way, "tag", k=str(key), v=str(value))

    ET.ElementTree(root).write(xml_path, encoding="utf-8", xml_declaration=True)
    return {
        "included_node_count": len(included_nodes),
        "selected_way_count": len(selected_ways),
        "traffic_signal_node_count": len(signal_nodes),
        **geometry_diagnostics,
    }




def _build_policy_filtered_xml(
    source_xml_path: Path,
    filtered_xml_path: Path,
) -> dict[str, Any]:
    """Build a policy-filtered XML while preserving original OSM way tags.

    Physical graph membership is determined by the road-selection policy.
    Access restrictions do not remove a physical road from the graph.
    """
    try:
        tree = ET.parse(source_xml_path)
    except (ET.ParseError, OSError) as exc:
        raise PilotExtractionError(
            f"could not read source OSM XML: {exc}"
        ) from exc

    source_root = tree.getroot()

    if source_root.tag != "osm":
        raise PilotExtractionError("source XML root must be an OSM element")

    source_nodes = source_root.findall("node")
    source_ways = source_root.findall("way")

    if not source_ways:
        raise PilotExtractionError("source OSM XML contains no ways")

    node_by_id = {
        node.attrib["id"]: node
        for node in source_nodes
        if "id" in node.attrib
    }

    included_ways: list[ET.Element] = []
    included_node_ids: set[str] = set()

    exclusion_reason_counts: dict[str, int] = {}
    effective_access_status_counts: dict[str, int] = {}
    routing_access_status_counts: dict[str, int] = {}
    routing_scope_counts: dict[str, int] = {}

    included_way_count = 0
    excluded_way_count = 0

    def increment(counter: dict[str, int], key: Any) -> None:
        normalized = str(key) if key is not None else "unspecified"
        counter[normalized] = counter.get(normalized, 0) + 1

    def set_way_tag(way: ET.Element, key: str, value: str) -> None:
        existing = [
            tag
            for tag in way.findall("tag")
            if tag.attrib.get("k") == key
        ]

        for tag in existing:
            way.remove(tag)

        ET.SubElement(way, "tag", k=key, v=value)

    for way in source_ways:
        tags = {
            tag.attrib["k"]: tag.attrib.get("v", "")
            for tag in way.findall("tag")
            if "k" in tag.attrib
        }

        decision = evaluate_road_tags(tags)

        increment(
            effective_access_status_counts,
            decision.get("effective_access_status"),
        )
        increment(
            routing_access_status_counts,
            decision.get("routing_access_status"),
        )
        increment(
            routing_scope_counts,
            decision.get("routing_scope"),
        )

        if not decision["included_in_general_road_graph"]:
            excluded_way_count += 1
            increment(
                exclusion_reason_counts,
                decision.get("exclusion_reason"),
            )
            continue

        included_way_count += 1
        included_ways.append(way)

        for nd in way.findall("nd"):
            ref = nd.attrib.get("ref")
            if ref is not None:
                included_node_ids.add(ref)

        vehicle_specific_json = json.dumps(
            decision.get("vehicle_specific_access", {}),
            sort_keys=True,
            separators=(",", ":"),
        )

        conditional_json = json.dumps(
            decision.get("conditional_access", {}),
            sort_keys=True,
            separators=(",", ":"),
        )

        annotations = {
            "traffic_twin_policy_id": str(decision["policy_id"]),
            "traffic_twin_included_in_general_road_graph": "true",
            "traffic_twin_is_area_feature": str(
                bool(decision.get("is_area_feature"))
            ).lower(),
            "traffic_twin_effective_access_key": (
                decision.get("effective_access_key") or ""
            ),
            "traffic_twin_effective_access_value": (
                decision.get("effective_access_value") or ""
            ),
            "traffic_twin_effective_access_status": str(
                decision["effective_access_status"]
            ),
            "traffic_twin_routing_access_status": str(
                decision["routing_access_status"]
            ),
            "traffic_twin_routing_scope": str(
                decision["routing_scope"]
            ),
            "traffic_twin_vehicle_specific_access_json": (
                vehicle_specific_json
            ),
            "traffic_twin_conditional_access_json": conditional_json,
        }

        for key, value in annotations.items():
            set_way_tag(way, key, value)

    if not included_ways:
        raise PilotExtractionError(
            "road-selection policy excluded every source OSM way"
        )

    missing_node_ids = sorted(
        included_node_ids.difference(node_by_id)
    )

    if missing_node_ids:
        preview = missing_node_ids[:10]
        raise PilotExtractionError(
            f"policy-filtered ways reference missing OSM nodes: {preview}"
        )

    retained_nodes = [
        node
        for node in source_nodes
        if node.attrib.get("id") in included_node_ids
    ]

    retained_signal_count = sum(
        any(
            tag.attrib.get("k") == "highway"
            and tag.attrib.get("v") == "traffic_signals"
            for tag in node.findall("tag")
        )
        for node in retained_nodes
    )

    filtered_root = ET.Element(source_root.tag, dict(source_root.attrib))

    for node in retained_nodes:
        filtered_root.append(node)

    for way in included_ways:
        filtered_root.append(way)

    filtered_xml_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        ET.ElementTree(filtered_root).write(
            filtered_xml_path,
            encoding="utf-8",
            xml_declaration=True,
        )
    except OSError as exc:
        raise PilotExtractionError(
            f"could not write policy-filtered OSM XML: {exc}"
        ) from exc

    return {
        "policy_id": "kathmandu_mixed_motor_vehicle_v1",
        "source_way_count": len(source_ways),
        "included_way_count": included_way_count,
        "excluded_way_count": excluded_way_count,
        "retained_node_count": len(retained_nodes),
        "retained_traffic_signal_node_count": retained_signal_count,
        "exclusion_reason_counts": dict(sorted(exclusion_reason_counts.items())),
        "effective_access_status_counts": dict(
            sorted(effective_access_status_counts.items())
        ),
        "routing_access_status_counts": dict(
            sorted(routing_access_status_counts.items())
        ),
        "routing_scope_counts": dict(sorted(routing_scope_counts.items())),
    }



# OSM node tags that must survive graph construction (traffic-control semantics).
POLICY_NODE_TAGS = (
    "highway",
    "junction",
    "traffic_signals",
    "traffic_signals:direction",
    "crossing",
    "name",
    "name:ne",
    "public_transport",
    "designation",
)

REQUIRED_POLICY_EDGE_TAGS = POLICY_GRAPH_TAGS


def _normalized_graphml_value(value: Any) -> Any:
    """Normalize scalar/list tag values without conflating list order."""
    if isinstance(value, dict):
        return tuple(sorted(
            (str(key), _normalized_graphml_value(item))
            for key, item in value.items()
        ))
    if isinstance(value, (list, tuple)):
        return tuple(_normalized_graphml_value(item) for item in value)

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            try:
                parsed = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return value
        if isinstance(parsed, (dict, list, tuple)):
            return _normalized_graphml_value(parsed)

    return str(value)


def _installed_distribution_version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def _canonical_ids(values: Any, label: str) -> set[str]:
    result = [str(value) for value in values]
    if len(result) != len(set(result)):
        raise PilotExtractionError(
            f"GraphML validation found colliding serialized {label}"
        )
    return set(result)


def _edge_identities(graph: nx.MultiDiGraph) -> set[tuple[str, str, str]]:
    identities = [
        (str(u), str(v), str(key))
        for u, v, key in graph.edges(keys=True)
    ]
    if len(identities) != len(set(identities)):
        raise PilotExtractionError(
            "GraphML validation found colliding serialized directed edge keys"
        )
    return set(identities)


def _edge_attribute_map(
    graph: nx.MultiDiGraph,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    return {
        (str(u), str(v), str(key)): data
        for u, v, key, data in graph.edges(keys=True, data=True)
    }


def _geometry_from_graphml(value: Any, edge_identity: tuple[str, str, str]):
    try:
        geometry = wkt.loads(value) if isinstance(value, str) else value
    except (TypeError, ValueError, GEOSException) as exc:
        raise PilotExtractionError(
            f"GraphML validation found malformed geometry on edge {edge_identity}"
        ) from exc

    if not hasattr(geometry, "equals_exact"):
        raise PilotExtractionError(
            f"GraphML validation found a non-geometry value on edge {edge_identity}"
        )
    return geometry


def _validate_graphml_roundtrip(
    graph: nx.MultiDiGraph,
    reloaded: nx.MultiDiGraph,
    settings: dict[str, Any],
) -> None:
    """Check graph identity and simulation-relevant OSM semantics after reload."""
    if not graph.is_directed() or not reloaded.is_directed():
        raise PilotExtractionError("GraphML roundtrip did not preserve directedness")
    if not graph.is_multigraph() or not reloaded.is_multigraph():
        raise PilotExtractionError("GraphML roundtrip did not preserve multigraph keys")

    expected_nodes = _canonical_ids(graph.nodes, "node IDs")
    actual_nodes = _canonical_ids(reloaded.nodes, "node IDs")
    if expected_nodes != actual_nodes:
        raise PilotExtractionError("GraphML roundtrip changed node IDs")

    expected_edges = _edge_identities(graph)
    actual_edges = _edge_identities(reloaded)
    if expected_edges != actual_edges:
        raise PilotExtractionError(
            "GraphML roundtrip changed directed edge identities or keys"
        )
    preserve_access_tags = settings.get("preserve_access_tags")
    if (
        not isinstance(preserve_access_tags, list)
        or any(not isinstance(tag, str) for tag in preserve_access_tags)
    ):
        raise PilotExtractionError(
            "GraphML validation requires a list of preserved access tags"
        )

    expected_signals = {
        str(node_id)
        for node_id, data in graph.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    }
    actual_signals = {
        str(node_id)
        for node_id, data in reloaded.nodes(data=True)
        if data.get("highway") == "traffic_signals"
    }
    if expected_signals != actual_signals:
        raise PilotExtractionError(
            "GraphML roundtrip changed traffic-signal node IDs"
        )

    source_nodes = {
        str(node_id): data for node_id, data in graph.nodes(data=True)
    }
    loaded_nodes = {
        str(node_id): data for node_id, data in reloaded.nodes(data=True)
    }
    for node_id, source_data in source_nodes.items():
        loaded_data = loaded_nodes[node_id]
        for coordinate in ("x", "y"):
            try:
                source_value = float(source_data[coordinate])
                loaded_value = float(loaded_data[coordinate])
            except (KeyError, TypeError, ValueError) as exc:
                raise PilotExtractionError(
                    f"GraphML node {node_id} is missing valid {coordinate} coordinates"
                ) from exc
            if not math.isfinite(source_value) or not math.isfinite(loaded_value):
                raise PilotExtractionError(
                    f"GraphML node {node_id} has non-finite {coordinate} coordinates"
                )
            if not math.isclose(
                source_value,
                loaded_value,
                rel_tol=0,
                abs_tol=1e-9,
            ):
                raise PilotExtractionError(
                    f"GraphML roundtrip changed node {node_id} coordinate {coordinate}"
                )

        for key in POLICY_NODE_TAGS:
            if key in source_data and (
                key not in loaded_data
                or _normalized_graphml_value(source_data[key])
                != _normalized_graphml_value(loaded_data[key])
            ):
                raise PilotExtractionError(
                    f"GraphML roundtrip changed node {node_id} tag {key}"
                )

    source_edges = _edge_attribute_map(graph)
    loaded_edges = _edge_attribute_map(reloaded)
    access_tags = preserve_access_tags
    for identity, source_data in source_edges.items():
        loaded_data = loaded_edges[identity]
        for key in ("osmid", "highway", *REQUIRED_POLICY_EDGE_TAGS):
            if key not in source_data or key not in loaded_data:
                raise PilotExtractionError(
                    f"GraphML edge {identity} is missing required attribute {key}"
                )
            if (
                _normalized_graphml_value(source_data[key])
                != _normalized_graphml_value(loaded_data[key])
            ):
                raise PilotExtractionError(
                    f"GraphML roundtrip changed edge {identity} attribute {key}"
                )

        try:
            source_length = float(source_data["length"])
            loaded_length = float(loaded_data["length"])
        except (KeyError, TypeError, ValueError) as exc:
            raise PilotExtractionError(
                f"GraphML edge {identity} is missing a valid length"
            ) from exc
        if (
            not math.isfinite(source_length)
            or not math.isfinite(loaded_length)
            or not math.isclose(source_length, loaded_length, rel_tol=1e-12)
        ):
            raise PilotExtractionError(
                f"GraphML roundtrip changed edge {identity} length"
            )

        for key in (*access_tags, "lanes", "maxspeed"):
            if key not in source_data:
                continue
            if key not in loaded_data or (
                _normalized_graphml_value(source_data[key])
                != _normalized_graphml_value(loaded_data[key])
            ):
                raise PilotExtractionError(
                    f"GraphML roundtrip changed edge {identity} attribute {key}"
                )

        if "geometry" in source_data:
            if "geometry" not in loaded_data:
                raise PilotExtractionError(
                    f"GraphML roundtrip removed edge {identity} geometry"
                )
            source_geometry = _geometry_from_graphml(
                source_data["geometry"],
                identity,
            )
            loaded_geometry = _geometry_from_graphml(
                loaded_data["geometry"],
                identity,
            )
            # OSMnx serializes WKT at finite decimal precision.
            if not source_geometry.equals_exact(loaded_geometry, tolerance=1e-6):
                raise PilotExtractionError(
                    f"GraphML roundtrip changed edge {identity} geometry"
                )


def _load_policy_graph(
    filtered_xml_path: Path,
    settings: dict[str, Any],
) -> nx.MultiDiGraph:
    """Load a policy-filtered OSM XML without losing way-level semantics.

    OSMnx useful tags are temporarily expanded so configured access tags
    and traffic_twin policy annotations survive XML parsing.

    Simplification is deliberately separate from XML loading. Distinct
    OSM way IDs remain separate edges so their routing annotations cannot
    be merged into ambiguous lists.
    """
    preserve_access_tags = settings.get("preserve_access_tags")

    if (
        not isinstance(preserve_access_tags, list)
        or not preserve_access_tags
        or any(
            not isinstance(tag, str) or not tag.strip()
            for tag in preserve_access_tags
        )
    ):
        raise PilotExtractionError(
            "osm_extraction.preserve_access_tags must be a non-empty "
            "list of non-empty strings"
        )

    for key in ("simplify", "retain_all"):
        if not isinstance(settings.get(key), bool):
            raise PilotExtractionError(
                f"osm_extraction.{key} must be a boolean"
            )

    original_useful_tags = ox.settings.useful_tags_way
    original_useful_node_tags = ox.settings.useful_tags_node

    expanded_useful_tags = list(
        dict.fromkeys(
            [
                *original_useful_tags,
                *preserve_access_tags,
                *POLICY_GRAPH_TAGS,
            ]
        )
    )

    expanded_node_tags = list(
        dict.fromkeys([*original_useful_node_tags, *POLICY_NODE_TAGS])
    )

    try:
        ox.settings.useful_tags_way = expanded_useful_tags
        ox.settings.useful_tags_node = expanded_node_tags

        graph = ox.graph_from_xml(
            filtered_xml_path,
            bidirectional=False,
            simplify=False,
            retain_all=settings["retain_all"],
        )

        if settings["simplify"]:
            graph = ox.simplification.simplify_graph(
                graph,
                node_attrs_include=["highway", "junction"],
                edge_attrs_differ=["osmid"],
            )

    except Exception as exc:
        raise PilotExtractionError(
            f"could not load policy-filtered OSM graph: {exc}"
        ) from exc

    finally:
        ox.settings.useful_tags_way = original_useful_tags
        ox.settings.useful_tags_node = original_useful_node_tags

    return graph

def _git_provenance() -> dict[str, Any]:
    try:
        revision = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return {"revision": None, "working_tree_dirty": None}

    return {
        "revision": revision or None,
        "working_tree_dirty": bool(status.strip()),
    }


def _staging_path(output_dir: Path, run_id: str) -> Path:
    return output_dir.parent / f".{output_dir.name}.staging-{run_id}"


def _verify_owned_directory(
    directory: Path,
    run_id: str,
    label: str,
) -> None:
    if directory.is_symlink() or not directory.is_dir():
        raise PilotExtractionError(
            f"refusing to remove or use {label} at {directory}: "
            "not a directory owned by this run"
        )
    if not run_id.isascii() or not run_id.isalnum():
        raise PilotExtractionError(
            f"refusing to remove or use {label} at {directory}: "
            "expected run ID is malformed"
        )

    marker_path = directory / RUN_MARKER_NAME
    if marker_path.is_symlink() or not marker_path.is_file():
        raise PilotExtractionError(
            f"refusing to remove or use {label} at {directory}: "
            "run marker is missing or invalid"
        )
    try:
        marker_run_id = marker_path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError) as exc:
        raise PilotExtractionError(
            f"could not verify {label} ownership at {directory}: {exc}"
        ) from exc
    if not marker_run_id.isascii() or not marker_run_id.isalnum():
        raise PilotExtractionError(
            f"refusing to remove or use {label} at {directory}: "
            "run marker is malformed"
        )
    if marker_run_id != run_id:
        raise PilotExtractionError(
            f"refusing to remove or use {label} at {directory}: run marker "
            "belongs to another run"
        )


def _remove_owned_directory(
    directory: Path,
    run_id: str,
    label: str,
) -> None:
    if not directory.exists() and not directory.is_symlink():
        return
    _verify_owned_directory(directory, run_id, label)
    try:
        shutil.rmtree(directory)
    except OSError as exc:
        raise PilotExtractionError(
            f"could not remove owned {label} at {directory}: {exc}"
        ) from exc


def _create_index_scratch_dir(run_id: str) -> Path:
    if not run_id.isascii() or not run_id.isalnum():
        raise PilotExtractionError("internal extraction run ID is invalid")
    try:
        scratch_dir = Path(
            tempfile.mkdtemp(prefix=f"traffic-twin-osm-index-{run_id}-")
        )
    except OSError as exc:
        raise PilotExtractionError(
            f"could not create OSM index scratch directory: {exc}"
        ) from exc

    try:
        (scratch_dir / RUN_MARKER_NAME).write_text(run_id, encoding="ascii")
    except OSError as exc:
        try:
            scratch_dir.rmdir()
        except OSError as cleanup_error:
            raise PilotExtractionError(
                f"could not mark OSM index scratch directory at {scratch_dir}: "
                f"{exc}; empty directory cleanup failed: {cleanup_error}"
            ) from exc
        raise PilotExtractionError(
            f"could not mark OSM index scratch directory at {scratch_dir}: {exc}"
        ) from exc
    return scratch_dir


def _cleanup_timed_out_staging(staging_dir: Path, run_id: str) -> None:
    _remove_owned_directory(staging_dir, run_id, "timed-out staging directory")


def _cleanup_timed_out_publication(output_dir: Path, run_id: str) -> None:
    if not output_dir.is_dir():
        return

    manifest_path = output_dir / "metadata.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            manifest = {}
        if (
            isinstance(manifest, dict)
            and manifest.get("completion_status") == "success"
        ):
            return

    _remove_owned_directory(output_dir, run_id, "timed-out output directory")


def _cleanup_terminated_worker_run(
    index_dir: Path,
    staging_dir: Path,
    output_dir: Path,
    run_id: str,
) -> list[str]:
    cleanup_errors = []
    try:
        _remove_owned_directory(
            index_dir,
            run_id,
            "OSM index scratch directory",
        )
    except (OSError, PilotExtractionError) as exc:
        cleanup_errors.append(
            f"OSM index scratch directory cleanup failed at {index_dir}: {exc}"
        )
    try:
        _cleanup_timed_out_staging(staging_dir, run_id)
    except (OSError, PilotExtractionError) as exc:
        cleanup_errors.append(
            f"staging cleanup failed at {staging_dir}: {exc}"
        )

    if output_dir.exists() or output_dir.is_symlink():
        try:
            _cleanup_timed_out_publication(output_dir, run_id)
        except (OSError, PilotExtractionError) as exc:
            cleanup_errors.append(f"incomplete output cleanup failed at {output_dir}: {exc}")
    return cleanup_errors


def _terminate_worker_and_wait(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        try:
            process.kill()
        except OSError:
            if process.poll() is None:
                raise
    process.communicate()


def _run_worker_process(
    command: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            _terminate_worker_and_wait(process)
        except OSError as terminate_error:
            raise PilotExtractionError(
                "could not confirm termination of the timed-out OSM worker"
            ) from terminate_error
        raise
    except BaseException as worker_error:
        try:
            _terminate_worker_and_wait(process)
        except OSError as terminate_error:
            raise PilotExtractionError(
                "could not confirm termination of the interrupted OSM worker"
            ) from worker_error
        raise

    return subprocess.CompletedProcess(
        command,
        process.returncode,
        stdout,
        stderr,
    )


def _require_output_file(path: Path, label: str) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise PilotExtractionError(
            f"{label} output is missing or empty: {path.name}"
        )


def _write_completion_manifest(
    output_dir: Path,
    metadata: dict[str, Any],
) -> None:
    temporary_path = output_dir / ".metadata.json.tmp"
    manifest_path = output_dir / "metadata.json"
    temporary_path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, manifest_path)
    _require_output_file(manifest_path, "completion manifest")


def _verify_manifest_hash(
    manifest_hash: Any,
    path: Path,
    label: str,
) -> None:
    if not isinstance(manifest_hash, str) or len(manifest_hash) != 64:
        raise PilotExtractionError(
            f"completion manifest has an invalid SHA-256 for {label}"
        )
    _require_output_file(path, label)
    try:
        actual_hash = _sha256_file(path)
    except OSError as exc:
        raise PilotExtractionError(
            f"could not verify {label} checksum: {exc}"
        ) from exc
    if actual_hash != manifest_hash:
        raise PilotExtractionError(
            f"completion manifest checksum mismatch for {label}"
        )


def _verify_completion_manifest(
    output_dir: Path,
    *,
    expected_metadata: dict[str, Any],
    pbf_path: Path,
    boundary_path: Path,
    config_path: Path,
    script_path: Path,
    run_id: str,
) -> dict[str, Any]:
    manifest_path = output_dir / "metadata.json"
    _require_output_file(manifest_path, "completion manifest")
    try:
        metadata = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotExtractionError(
            f"completion manifest is unreadable or invalid: {exc}"
        ) from exc
    if not isinstance(metadata, dict):
        raise PilotExtractionError("completion manifest must be a JSON object")
    if metadata != expected_metadata:
        raise PilotExtractionError(
            "completion manifest contents differ from generated provenance"
        )
    if metadata.get("completion_status") != "success":
        raise PilotExtractionError(
            "completion manifest does not record successful completion"
        )
    if metadata.get("run_id") != run_id:
        raise PilotExtractionError("completion manifest run ID does not match")
    sumo_readiness = metadata.get("sumo_readiness")
    geometry_completeness = metadata.get("geometry_completeness")
    if not isinstance(sumo_readiness, dict) or sumo_readiness.get(
        "sumo_ready"
    ) is not False:
        raise PilotExtractionError(
            "completion manifest must not claim SUMO readiness"
        )
    if not isinstance(geometry_completeness, dict) or geometry_completeness.get(
        "authoritative"
    ) is not False:
        raise PilotExtractionError(
            "completion manifest must not claim authoritative geometry"
        )
    marker_path = output_dir / RUN_MARKER_NAME
    try:
        marker_run_id = marker_path.read_text(encoding="ascii")
    except OSError as exc:
        raise PilotExtractionError(
            "completion manifest run ownership marker is missing"
        ) from exc
    if marker_run_id != run_id:
        raise PilotExtractionError(
            "completion manifest run ownership marker does not match"
        )

    provenance = metadata.get("provenance")
    if not isinstance(provenance, dict):
        raise PilotExtractionError("completion manifest has no provenance")
    artifacts = provenance.get("artifacts")
    if not isinstance(artifacts, dict):
        raise PilotExtractionError("completion manifest has no artifact hashes")
    source_pbf = provenance.get("source_pbf")
    boundary_provenance = provenance.get("boundary")
    config_provenance = provenance.get("configuration")
    script_provenance = provenance.get("extraction_script")
    if not all(
        isinstance(section, dict)
        for section in (
            source_pbf,
            boundary_provenance,
            config_provenance,
            script_provenance,
        )
    ):
        raise PilotExtractionError(
            "completion manifest has incomplete input provenance"
        )

    staged_hashes = (
        (artifacts.get("source_osm_xml_sha256"), output_dir / "pilot.osm.xml", "source OSM XML"),
        (
            artifacts.get("policy_osm_xml_sha256"),
            output_dir / "pilot.policy.osm.xml",
            "policy-filtered OSM XML",
        ),
        (artifacts.get("graphml_sha256"), output_dir / "drive.graphml", "GraphML"),
        (
            boundary_provenance.get("sha256"),
            output_dir / "boundary.geojson",
            "boundary snapshot",
        ),
        (
            config_provenance.get("sha256"),
            output_dir / "network-config.yaml",
            "configuration snapshot",
        ),
    )
    for expected_hash, path, label in staged_hashes:
        _verify_manifest_hash(expected_hash, path, label)

    external_hashes = (
        (
            source_pbf.get("sha256"),
            pbf_path,
            "source PBF",
        ),
        (
            boundary_provenance.get("sha256"),
            boundary_path,
            "boundary input",
        ),
        (
            config_provenance.get("sha256"),
            config_path,
            "configuration input",
        ),
        (
            script_provenance.get("sha256"),
            script_path,
            "extraction script",
        ),
    )
    for expected_hash, path, label in external_hashes:
        _verify_manifest_hash(expected_hash, path, label)

    if source_pbf.get("file") != pbf_path.name:
        raise PilotExtractionError(
            "completion manifest source PBF identity does not match"
        )
    if config_provenance.get("snapshot_file") != "network-config.yaml":
        raise PilotExtractionError(
            "completion manifest configuration snapshot identity does not match"
        )
    boundary_metadata = metadata.get("boundary")
    road_network = metadata.get("road_network")
    if (
        not isinstance(boundary_metadata, dict)
        or boundary_metadata.get("sha256") != boundary_provenance.get("sha256")
    ):
        raise PilotExtractionError(
            "completion manifest boundary checksums disagree"
        )
    if (
        not isinstance(road_network, dict)
        or road_network.get("graphml_sha256") != artifacts.get("graphml_sha256")
    ):
        raise PilotExtractionError(
            "completion manifest GraphML checksums disagree"
        )
    return metadata


def extract_pilot(
    *,
    boundary_path: Path = BOUNDARY_PATH,
    output_dir: Path = OUTPUT_DIR,
    pbf_path: Path = PBF_PATH,
    _run_id: str | None = None,
    _index_dir: Path | None = None,
) -> dict[str, Any]:
    """Build and publish a complete graph into a new output directory only."""
    output_dir = Path(output_dir).absolute()
    pbf_path = Path(pbf_path).absolute()
    if output_dir.exists() or output_dir.is_symlink():
        raise PilotExtractionError(
            f"output directory already exists; refusing to overwrite: {output_dir}"
        )

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    run_id = _run_id or uuid4().hex
    if not run_id.isalnum():
        raise PilotExtractionError("internal extraction run ID is invalid")
    staging_dir = _staging_path(output_dir, run_id)
    try:
        staging_dir.mkdir()
    except FileExistsError as exc:
        raise PilotExtractionError(
            f"extraction staging directory already exists: {staging_dir}"
        ) from exc
    marker_path = staging_dir / RUN_MARKER_NAME

    published = False
    try:
        marker_path.write_text(run_id, encoding="ascii")
        if _index_dir is not None:
            _index_dir = Path(_index_dir).absolute()
            _verify_owned_directory(
                _index_dir,
                run_id,
                "OSM index scratch directory",
            )
        config_path = ROOT / "configs/network/network.yaml"
        config_bytes = config_path.read_bytes()
        config_snapshot_path = staging_dir / "network-config.yaml"
        config_snapshot_path.write_bytes(config_bytes)
        network_settings = _load_network_settings(config_snapshot_path)
        polygon, area_km2, boundary_sha256 = _load_pilot_polygon(
            boundary_path,
            snapshot_path=staging_dir / "boundary.geojson",
        )
        snapshot_md5, snapshot_sha256 = _verify_snapshot(pbf_path)
        script_path = Path(__file__).resolve()
        script_sha256 = _sha256_file(script_path)

        xml_path = staging_dir / "pilot.osm.xml"
        if _index_dir is None:
            xml_counts = _build_pilot_xml(pbf_path, polygon, xml_path)
        else:
            xml_counts = _build_pilot_xml(
                pbf_path,
                polygon,
                xml_path,
                index_path=_index_dir / "node-locations.store",
            )
        _require_output_file(xml_path, "source OSM XML")

        policy_xml_path = staging_dir / "pilot.policy.osm.xml"
        policy_counts = _build_policy_filtered_xml(
            xml_path,
            policy_xml_path,
        )
        _require_output_file(policy_xml_path, "policy-filtered OSM XML")

        graph = _load_policy_graph(policy_xml_path, network_settings)
        graph = _truncate_pilot_graph(
            graph,
            polygon,
            settings=network_settings,
        )
        if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
            raise PilotExtractionError(
                "snapshot extraction returned an empty pilot road graph"
            )

        graph_path = staging_dir / "drive.graphml"
        ox.save_graphml(graph, filepath=graph_path)
        _require_output_file(graph_path, "GraphML")
        try:
            reloaded = ox.load_graphml(graph_path)
        except Exception as exc:
            raise PilotExtractionError(
                f"could not reload generated GraphML: {exc}"
            ) from exc
        _validate_graphml_roundtrip(graph, reloaded, network_settings)

        graph_sha256 = _sha256_file(graph_path)
        summary = _graph_summary(reloaded)
        metadata = {
            "run_id": run_id,
            "completion_status": "success",
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "scope": PILOT_NAME,
            "scope_is_full_valley": False,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "boundary": {
                "url": BOUNDARY_URL,
                "file": Path(boundary_path).name,
                "license": "CC BY 4.0",
                "sha256": boundary_sha256,
                "crs": "OGC:CRS84 / EPSG:4326",
                "area_km2_epsg32645": round(area_km2, 3),
                "osm_relation_id_for_name_crosscheck": OSM_RELATION_ID,
            },
            "provenance": {
                "source_pbf": {
                    "url": PBF_URL,
                    "file": pbf_path.name,
                    "size_bytes": pbf_path.stat().st_size,
                    "md5": snapshot_md5,
                    "sha256": snapshot_sha256,
                },
                "boundary": {
                    "url": BOUNDARY_URL,
                    "file": Path(boundary_path).name,
                    "sha256": boundary_sha256,
                },
                "configuration": {
                    "path": str(config_path.relative_to(ROOT)),
                    "snapshot_file": config_snapshot_path.name,
                    "sha256": hashlib.sha256(config_bytes).hexdigest(),
                },
                "extraction_script": {
                    "path": str(script_path.relative_to(ROOT)),
                    "sha256": script_sha256,
                },
                "git": _git_provenance(),
                "runtime": {
                    "python": platform.python_version(),
                    "osmnx": ox.__version__,
                    "networkx": nx.__version__,
                    "geospatial_libraries": {
                        "pyproj": pyproj.__version__,
                        "shapely": shapely.__version__,
                        "pyosmium": _installed_distribution_version(
                            "osmium"
                        ),
                    },
                },
                "settings": dict(network_settings),
                "input_geometry_quality": {
                    key: xml_counts[key]
                    for key in (
                        "missing_node_reference_count",
                        "ways_affected_by_missing_locations",
                        "ways_skipped_missing_locations",
                        "invalid_node_coordinate_count",
                        "ways_affected_by_invalid_coordinates",
                        "invalid_geometry_count",
                        "ways_skipped_invalid_geometry",
                        "ways_without_indexed_locations",
                    )
                },
                "artifacts": {
                    "source_osm_xml_sha256": _sha256_file(xml_path),
                    "policy_osm_xml_sha256": _sha256_file(policy_xml_path),
                    "graphml_sha256": graph_sha256,
                },
            },
            "road_network": {
                "source": "OpenStreetMap contributors",
                "attribution": "© OpenStreetMap contributors",
                "license": "ODbL 1.0",
                "snapshot_url": PBF_URL,
                "snapshot_md5": snapshot_md5,
                "snapshot_file": pbf_path.name,
                "snapshot_method": "Nepal PBF clipped locally to the pinned municipal polygon",
                "osm_xml_file": xml_path.name,
                "osm_xml_included_node_count": xml_counts["included_node_count"],
                "osm_xml_selected_way_count": xml_counts["selected_way_count"],
                "policy_id": policy_counts["policy_id"],
                "policy_filtered_osm_xml_file": policy_xml_path.name,
                "policy_source_way_count": policy_counts["source_way_count"],
                "policy_included_way_count": policy_counts["included_way_count"],
                "policy_excluded_way_count": policy_counts["excluded_way_count"],
                "policy_retained_node_count": policy_counts["retained_node_count"],
                "policy_retained_traffic_signal_node_count": (
                    policy_counts["retained_traffic_signal_node_count"]
                ),
                "policy_exclusion_reason_counts": (
                    policy_counts["exclusion_reason_counts"]
                ),
                "policy_effective_access_status_counts": (
                    policy_counts["effective_access_status_counts"]
                ),
                "policy_routing_access_status_counts": (
                    policy_counts["routing_access_status_counts"]
                ),
                "policy_routing_scope_counts": (
                    policy_counts["routing_scope_counts"]
                ),
                "network_type": network_settings["network_type"],
                "simplify": network_settings["simplify"],
                "retain_all": network_settings["retain_all"],
                "truncate_by_edge": network_settings["truncate_by_edge"],
                "graphml_sha256": graph_sha256,
                **summary,
            },
            "sumo_readiness": {
                "status": "not_assessed",
                "sumo_ready": False,
            },
            "geometry_completeness": {
                "status": "complete_for_candidate_highway_ways",
                "missing_node_reference_count": xml_counts[
                    "missing_node_reference_count"
                ],
                "invalid_node_coordinate_count": xml_counts[
                    "invalid_node_coordinate_count"
                ],
                "invalid_geometry_count": xml_counts["invalid_geometry_count"],
                "ways_without_indexed_locations": xml_counts[
                    "ways_without_indexed_locations"
                ],
                "authoritative": False,
            },
            "interpretation": (
                "OSM mapping coverage metrics describe this extraction only. "
                "They are not traffic counts, calibration results, evidence "
                "of Kathmandu traffic performance, or a claim of SUMO readiness."
            ),
        }

        current_snapshot_md5, current_snapshot_sha256 = _verify_snapshot(pbf_path)
        if (current_snapshot_md5, current_snapshot_sha256) != (
            snapshot_md5,
            snapshot_sha256,
        ):
            raise PilotExtractionError(
                "source PBF changed during extraction; refusing to publish"
            )

        _write_completion_manifest(staging_dir, metadata)
        _verify_completion_manifest(
            staging_dir,
            expected_metadata=metadata,
            pbf_path=pbf_path,
            boundary_path=boundary_path,
            config_path=config_path,
            script_path=script_path,
            run_id=run_id,
        )

        if output_dir.exists() or output_dir.is_symlink():
            raise PilotExtractionError(
                "output directory appeared during extraction; refusing to "
                f"publish over it: {output_dir}"
            )
        # Staging is a sibling, so this is a same-volume directory rename.
        # On Windows, rename fails rather than replacing an existing target.
        staging_dir.rename(output_dir)
        published = True
        _verify_completion_manifest(
            output_dir,
            expected_metadata=metadata,
            pbf_path=pbf_path,
            boundary_path=boundary_path,
            config_path=config_path,
            script_path=script_path,
            run_id=run_id,
        )
        (output_dir / RUN_MARKER_NAME).unlink()
        return metadata
    except BaseException as extraction_error:
        cleanup_errors = []
        if staging_dir.exists() or staging_dir.is_symlink():
            try:
                _remove_owned_directory(
                    staging_dir,
                    run_id,
                    "staging output",
                )
            except (OSError, PilotExtractionError) as cleanup_error:
                cleanup_errors.append(
                    f"staging output could not be removed at "
                    f"{staging_dir}: {cleanup_error}"
                )
        if published and (output_dir.exists() or output_dir.is_symlink()):
            try:
                _remove_owned_directory(
                    output_dir,
                    run_id,
                    "published output",
                )
            except (OSError, PilotExtractionError) as cleanup_error:
                cleanup_errors.append(
                    f"uncompleted published output could not be removed at "
                    f"{output_dir}: {cleanup_error}"
                )
        if cleanup_errors:
            raise PilotExtractionError(
                f"extraction failed ({extraction_error}); "
                + "; ".join(cleanup_errors)
            ) from extraction_error
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--pbf", type=Path, default=PBF_PATH)
    parser.add_argument("--boundary", type=Path, default=BOUNDARY_PATH)
    parser.add_argument("--index-dir", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    output_dir = args.output_dir.absolute()
    pbf_path = args.pbf.absolute()
    boundary_path = args.boundary.absolute()

    if args.worker:
        if args.index_dir is None:
            raise SystemExit("OSM extraction worker requires an index scratch directory")
        result = extract_pilot(
            boundary_path=boundary_path,
            output_dir=output_dir,
            pbf_path=pbf_path,
            _run_id=os.environ.get("TRAFFIC_TWIN_RUN_ID"),
            _index_dir=args.index_dir,
        )
        print(json.dumps(result, indent=2))
    else:
        if output_dir.exists() or output_dir.is_symlink():
            raise SystemExit(
                f"output directory already exists; refusing to overwrite: "
                f"{output_dir}"
            )
        run_id = uuid4().hex
        staging_dir = _staging_path(output_dir, run_id)
        index_dir = _create_index_scratch_dir(run_id)
        worker_command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            "--output-dir",
            str(output_dir),
            "--pbf",
            str(pbf_path),
            "--boundary",
            str(boundary_path),
            "--index-dir",
            str(index_dir),
        ]
        try:
            completed = _run_worker_process(
                worker_command,
                cwd=ROOT,
                timeout=MAX_EXTRACTION_SECONDS,
                env={**os.environ, "TRAFFIC_TWIN_RUN_ID": run_id},
            )
        except subprocess.TimeoutExpired as exc:
            cleanup_errors = _cleanup_terminated_worker_run(
                index_dir,
                staging_dir,
                output_dir,
                run_id,
            )
            if cleanup_errors:
                raise SystemExit(
                    "OSM extraction timed out; " + "; ".join(cleanup_errors)
                ) from exc
            raise SystemExit(
                f"OSM extraction exceeded the {MAX_EXTRACTION_SECONDS}-second "
                "wall-clock limit; the worker was terminated and was not retried"
            ) from exc
        except KeyboardInterrupt:
            cleanup_errors = _cleanup_terminated_worker_run(
                index_dir,
                staging_dir,
                output_dir,
                run_id,
            )
            if cleanup_errors:
                print(
                    "OSM extraction was interrupted; "
                    + "; ".join(cleanup_errors),
                    file=sys.stderr,
                )
            raise
        except PilotExtractionError as exc:
            raise SystemExit(
                f"{exc}; index scratch was retained at {index_dir} because "
                "worker termination could not be confirmed"
            ) from exc
        except OSError as exc:
            cleanup_errors = _cleanup_terminated_worker_run(
                index_dir,
                staging_dir,
                output_dir,
                run_id,
            )
            if cleanup_errors:
                raise SystemExit(
                    f"could not start OSM extraction worker ({exc}); index "
                    "scratch/workspace cleanup failed: "
                    + "; ".join(cleanup_errors)
                ) from exc
            raise SystemExit(f"could not start OSM extraction worker: {exc}") from exc

        cleanup_errors = _cleanup_terminated_worker_run(
            index_dir,
            staging_dir,
            output_dir,
            run_id,
        )
        if cleanup_errors:
            if completed.stdout:
                print(completed.stdout, end="")
            if completed.stderr:
                print(completed.stderr, file=sys.stderr, end="")
            raise SystemExit(
                f"worker exited with status {completed.returncode}; OSM index "
                "scratch/workspace cleanup failed: "
                + "; ".join(cleanup_errors)
                + "; verified completed output was preserved"
            )
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.returncode:
            if completed.stderr:
                print(completed.stderr, file=sys.stderr, end="")
            raise SystemExit(completed.returncode)
