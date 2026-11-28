"""Download one pinned administrative boundary and build an OSM graph pilot.

Outputs are written under datasets/external/osm and are intentionally ignored
by Git. The script makes one OSMnx extraction call and does not retry manually.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import networkx as nx
import osmnx as ox
import osmium
from pyproj import Transformer
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, shape
from shapely import transform as shapely_transform


ROOT = Path(__file__).resolve().parents[1]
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


class PilotExtractionError(RuntimeError):
    """Raised when the pinned pilot boundary or graph output is invalid."""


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


def _load_pilot_polygon(path: Path = BOUNDARY_PATH) -> tuple[Polygon | MultiPolygon, float, str]:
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
    except (TypeError, ValueError) as exc:
        raise PilotExtractionError(f"invalid municipality geometry: {exc}") from exc
    if not isinstance(polygon, (Polygon, MultiPolygon)) or polygon.is_empty or not polygon.is_valid:
        raise PilotExtractionError("Kathmandu boundary must be a valid, non-empty polygon")
    return polygon


def _graph_summary(graph: nx.MultiDiGraph) -> dict[str, Any]:
    components = list(nx.weakly_connected_components(graph))
    largest = max((len(component) for component in components), default=0)
    edges = list(graph.edges(data=True))
    return {
        "node_count": graph.number_of_nodes(),
        "directed_edge_count": graph.number_of_edges(),
        "weak_component_count": len(components),
        "largest_weak_component_nodes": largest,
        "largest_weak_component_fraction": largest / graph.number_of_nodes() if graph.number_of_nodes() else 0,
        "edge_length_km_sum_directed": sum(float(data.get("length", 0)) for _, _, data in edges) / 1000,
        "edges_with_maxspeed_tag": sum("maxspeed" in data for _, _, data in edges),
        "edges_with_lanes_tag": sum("lanes" in data for _, _, data in edges),
        "traffic_signal_node_count": sum(data.get("highway") == "traffic_signals" for _, data in graph.nodes(data=True)),
    }


def _verify_snapshot(path: Path) -> str:
    if not path.is_file():
        raise PilotExtractionError(
            f"snapshot PBF not found at {path}; download it from {PBF_URL}"
        )
    digest = hashlib.md5()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    snapshot_md5 = digest.hexdigest()
    if snapshot_md5 != PBF_MD5:
        raise PilotExtractionError(
            f"snapshot PBF MD5 mismatch (expected {PBF_MD5}, got {snapshot_md5}); do not use an unpinned snapshot"
        )
    return snapshot_md5


def _build_pilot_xml(pbf_path: Path, polygon: Polygon | MultiPolygon, xml_path: Path) -> dict[str, int]:
    node_locations: dict[int, tuple[float, float]] = {}
    selected_ways: dict[int, tuple[list[int], dict[str, str]]] = {}
    signal_nodes: dict[int, tuple[float, float, dict[str, str]]] = {}

    min_lon, min_lat, max_lon, max_lat = polygon.buffer(0.02).bounds
    index = osmium.index.create_map("sparse_mem_array")

    class NodeIndexHandler(osmium.SimpleHandler):
        def node(self, node: Any) -> None:
            location = node.location
            if not location.valid():
                return
            lon, lat = location.lon, location.lat
            if not (min_lon <= lon <= max_lon and min_lat <= lat <= max_lat):
                return
            index.set(node.id, location)
            tags = dict(node.tags)
            if tags.get("highway") == "traffic_signals" and polygon.covers(Point(lon, lat)):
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
            if "highway" not in way.tags:
                return
            points: list[tuple[float, float]] = []
            refs: list[int] = []
            for ref in way.nodes:
                location = ref.location
                if not location.valid():
                    continue
                point = (location.lon, location.lat)
                points.append(point)
                refs.append(ref.ref)
                node_locations[ref.ref] = point
            if len(points) < 2:
                return
            line = LineString(points)
            if polygon.covers(Point(points[0])) or polygon.covers(Point(points[-1])):
                selected_ways[way.id] = (refs, dict(way.tags))
            elif polygon.intersects(line):
                selected_ways[way.id] = (refs, dict(way.tags))

    locations = osmium.NodeLocationsForWays(index)
    locations.ignore_errors()
    reader = osmium.io.Reader(str(pbf_path))
    osmium.apply(reader, locations, PilotHandler())
    reader.close()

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
    }


def extract_pilot(*, boundary_path: Path = BOUNDARY_PATH, output_dir: Path = OUTPUT_DIR) -> dict[str, Any]:
    """Build, save, reload, and summarize one snapshot-backed drive graph for the pilot."""
    polygon, area_km2, boundary_sha256 = _load_pilot_polygon(boundary_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    pbf_path = output_dir / PBF_PATH.name
    snapshot_md5 = _verify_snapshot(pbf_path)
    xml_path = output_dir / "pilot.osm.xml"
    xml_counts = _build_pilot_xml(pbf_path, polygon, xml_path)

    graph = ox.graph_from_xml(xml_path, simplify=True, retain_all=True)
    graph = ox.truncate.truncate_graph_polygon(graph, polygon, truncate_by_edge=True)
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        raise PilotExtractionError("snapshot extraction returned an empty pilot drive graph")

    output_dir.mkdir(parents=True, exist_ok=True)
    graph_path = output_dir / "drive.graphml"
    ox.save_graphml(graph, filepath=graph_path)
    reloaded = ox.load_graphml(graph_path)
    if (graph.number_of_nodes(), graph.number_of_edges()) != (
        reloaded.number_of_nodes(),
        reloaded.number_of_edges(),
    ):
        raise PilotExtractionError("GraphML roundtrip changed node or edge counts")

    graph_sha256 = hashlib.sha256(graph_path.read_bytes()).hexdigest()
    summary = _graph_summary(reloaded)
    metadata = {
        "scope": PILOT_NAME,
        "scope_is_full_valley": False,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "boundary": {
            "url": BOUNDARY_URL,
            "license": "CC BY 4.0",
            "sha256": boundary_sha256,
            "crs": "OGC:CRS84 / EPSG:4326",
            "area_km2_epsg32645": round(area_km2, 3),
            "osm_relation_id_for_name_crosscheck": OSM_RELATION_ID,
        },
        "road_network": {
            "source": "OpenStreetMap contributors",
            "attribution": "© OpenStreetMap contributors",
            "license": "ODbL 1.0",
            "snapshot_url": PBF_URL,
            "snapshot_md5": snapshot_md5,
            "snapshot_file": PBF_PATH.name,
            "snapshot_method": "Nepal PBF clipped locally to the pinned municipal polygon",
            "osm_xml_file": xml_path.name,
            "osm_xml_included_node_count": xml_counts["included_node_count"],
            "osm_xml_selected_way_count": xml_counts["selected_way_count"],
            "network_type": "drive",
            "simplify": True,
            "retain_all": True,
            "truncate_by_edge": True,
            "osmnx_version": ox.__version__,
            "networkx_version": nx.__version__,
            "python_version": platform.python_version(),
            "graph_created_date": graph.graph.get("created_date"),
            "graphml_sha256": graph_sha256,
            **summary,
        },
        "interpretation": (
            "OSM mapping coverage metrics describe this extraction only. They are not traffic counts, "
            "calibration results, or evidence of Kathmandu traffic performance."
        ),
    }
    (output_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return metadata


if __name__ == "__main__":
    if "--worker" in sys.argv:
        result = extract_pilot()
        print(json.dumps(result, indent=2))
    else:
        try:
            completed = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--worker"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=MAX_EXTRACTION_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SystemExit(
                f"OSM extraction exceeded the {MAX_EXTRACTION_SECONDS}-second wall-clock limit; "
                "the worker was terminated and was not retried"
            ) from exc
        if completed.stdout:
            print(completed.stdout, end="")
        if completed.returncode:
            if completed.stderr:
                print(completed.stderr, file=sys.stderr, end="")
            raise SystemExit(completed.returncode)
