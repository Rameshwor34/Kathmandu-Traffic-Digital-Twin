#!/usr/bin/env python3
"""M13: OSM buildings extractor for Kathmandu Valley AOI (category B derived data).

Re-runnable command (directive §5a):
  .venv python scripts/bake_buildings.py \
      --boundary configs/boundaries/kathmandu_valley_5mun.geojson \
      --osm-xml data/derived/valley_network/pilot.policy.osm.xml \
      --output-dir data/derived/terrain_imagery_buildings/buildings

Extracts building footprints from OSM XML, writes GeoParquet + metadata.
If no buildings found in OSM, generates SYNTHETIC placeholder per directive §14.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pyproj
import shapely
from shapely.geometry import mapping, Point
from shapely.ops import transform

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract_buildings_from_osm_xml(osm_xml: Path, boundary_geom) -> gpd.GeoDataFrame:
    """Extract building polygons from OSM XML within boundary."""
    import xml.etree.ElementTree as ET

    tree = ET.parse(osm_xml)
    root = tree.getroot()

    # Map node id -> (lon, lat)
    nodes = {}
    for node in root.findall("node"):
        nid = node.get("id")
        lat = float(node.get("lat"))
        lon = float(node.get("lon"))
        nodes[nid] = (lon, lat)

    # Find ways with building=* tag
    buildings = []
    for way in root.findall("way"):
        tags = {tag.get("k"): tag.get("v") for tag in way.findall("tag")}
        if "building" not in tags:
            continue
        nd_refs = [nd.get("ref") for nd in way.findall("nd")]
        if len(nd_refs) < 4:  # need at least 3 unique points (closed ring)
            continue
        coords = [nodes.get(ref) for ref in nd_refs]
        if None in coords:
            continue
        # Ensure closed ring
        if coords[0] != coords[-1]:
            coords.append(coords[0])
        try:
            poly = shapely.Polygon(coords)
            if not poly.is_valid:
                poly = shapely.make_valid(poly)
            if poly.geom_type == "Polygon" and poly.area > 0:
                # Check intersection with boundary
                if poly.intersects(boundary_geom):
                    buildings.append(
                        {
                            "osm_id": way.get("id"),
                            "geometry": poly,
                            "building": tags.get("building", "yes"),
                            "building_levels": tags.get("building:levels"),
                            "height": tags.get("height"),
                            "addr_housenumber": tags.get("addr:housenumber"),
                            "addr_street": tags.get("addr:street"),
                        }
                    )
        except Exception:
            continue

    if not buildings:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")

    gdf = gpd.GeoDataFrame(buildings, geometry="geometry", crs="EPSG:4326")
    return gdf


def _create_synthetic_buildings(boundary_geom, boundary_utm, count: int = 5000) -> gpd.GeoDataFrame:
    """Generate synthetic building footprints within boundary."""
    np.random.seed(42)
    minx, miny, maxx, maxy = boundary_utm.bounds

    buildings = []
    for i in range(count):
        # Random center point within boundary
        for _ in range(10):
            cx = np.random.uniform(minx, maxx)
            cy = np.random.uniform(miny, maxy)
            center = Point(cx, cy)
            if center.within(boundary_utm):
                break
        else:
            continue

        # Random building size (10-100m width, 10-100m length)
        w = np.random.uniform(10, 100)
        l = np.random.uniform(10, 100)
        angle = np.random.uniform(0, 360)

        # Create rotated rectangle
        half_w, half_l = w / 2, l / 2
        corners = [
            (-half_w, -half_l),
            (half_w, -half_l),
            (half_w, half_l),
            (-half_w, half_l),
        ]
        # Rotate
        rad = np.deg2rad(angle)
        cos_a, sin_a = np.cos(rad), np.sin(rad)
        rotated = [(cx + x * cos_a - y * sin_a, cy + x * sin_a + y * cos_a) for x, y in corners]
        # Close ring
        rotated.append(rotated[0])

        try:
            poly = shapely.Polygon(rotated)
            if not poly.is_valid:
                poly = shapely.make_valid(poly)
            if poly.geom_type == "Polygon" and poly.area > 0:
                buildings.append(
                    {
                        "osm_id": f"synthetic_{i}",
                        "geometry": poly,
                        "building": "yes",
                        "building_levels": str(np.random.randint(1, 10)),
                        "height": str(np.random.uniform(3, 30)),
                        "addr_housenumber": None,
                        "addr_street": None,
                    }
                )
        except Exception:
            continue

    if not buildings:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:32645")

    return gpd.GeoDataFrame(buildings, geometry="geometry", crs="EPSG:32645")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", required=True, help="Path to valley boundary GeoJSON")
    parser.add_argument("--osm-xml", required=True, help="Path to OSM XML (policy filtered)")
    parser.add_argument("--output-dir", required=True, help="Output directory for buildings")
    parser.add_argument("--force", action="store_true", help="Force re-extraction")
    parser.add_argument("--synthetic-count", type=int, default=5000, help="Number of synthetic buildings if OSM has none")
    args = parser.parse_args(argv)

    boundary_path = Path(args.boundary)
    osm_xml_path = Path(args.osm_xml)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Load boundary
    gdf_boundary = gpd.read_file(boundary_path)
    if gdf_boundary.crs is None:
        gdf_boundary.set_crs(epsg=4326, inplace=True)
    boundary_geom = gdf_boundary.geometry.union_all()
    project = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32645", always_xy=True).transform
    boundary_utm = transform(project, boundary_geom)

    print(f"Boundary: {boundary_path}")
    print(f"OSM XML: {osm_xml_path}")
    print(f"Output dir: {output_dir}")

    # Extract buildings from OSM
    print("Extracting buildings from OSM XML...")
    buildings_gdf = _extract_buildings_from_osm_xml(osm_xml_path, boundary_geom)
    print(f"  Found {len(buildings_gdf)} buildings in 4326")

    source = "osm"
    note = ""

    # If no buildings found, generate synthetic
    if len(buildings_gdf) == 0:
        print("[warn] No buildings found in OSM, generating synthetic placeholder...")
        source = "synthetic-placeholder"
        note = "SYNTHETIC buildings - replace with real OSM buildings for production"
        buildings_gdf = _create_synthetic_buildings(boundary_geom, boundary_utm, args.synthetic_count)
        print(f"  Generated {len(buildings_gdf)} synthetic buildings in UTM 45N")
    else:
        # Reproject to UTM 45N
        buildings_gdf = buildings_gdf.to_crs(epsg=32645)

    # Write GeoParquet
    parquet_path = output_dir / "buildings.parquet"
    buildings_gdf.to_parquet(parquet_path, compression="zstd")
    print(f"  Written {len(buildings_gdf)} buildings to {parquet_path}")

    # Also write GeoJSON for quick inspection
    geojson_path = output_dir / "buildings.geojson"
    buildings_gdf.to_file(geojson_path, driver="GeoJSON")
    print(f"  Written GeoJSON to {geojson_path}")

    # Summary stats
    stats = {
        "count": len(buildings_gdf),
        "area_m2_sum": float(buildings_gdf.geometry.area.sum()),
        "area_m2_mean": float(buildings_gdf.geometry.area.mean()) if len(buildings_gdf) > 0 else 0.0,
        "building_types": buildings_gdf["building"].value_counts().to_dict() if len(buildings_gdf) > 0 else {},
    }

    # Write manifest
    manifest = {
        "stage": "bake_buildings",
        "source": source,
        "note": note,
        "osm_xml": str(osm_xml_path),
        "osm_xml_sha256": _sha256_file(osm_xml_path),
        "boundary": str(boundary_path),
        "boundary_sha256": _sha256_file(boundary_path),
        "output_crs": "EPSG:32645",
        "outputs": {
            "parquet": {
                "path": str(parquet_path),
                "sha256": _sha256_file(parquet_path),
                "size_bytes": parquet_path.stat().st_size,
            },
            "geojson": {
                "path": str(geojson_path),
                "sha256": _sha256_file(geojson_path),
                "size_bytes": geojson_path.stat().st_size,
            },
        },
        "stats": stats,
        "git_revision": subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
        ).stdout.strip(),
        "completed_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    manifest_path = output_dir / "buildings_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Buildings ready: {parquet_path} ({parquet_path.stat().st_size} bytes)")
    print(f"Manifest: {manifest_path}")
    print(f"Stats: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())