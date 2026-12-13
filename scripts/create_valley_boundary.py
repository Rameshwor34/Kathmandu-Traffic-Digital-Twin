#!/usr/bin/env python
"""Create Kathmandu Valley boundary from Bagmati district GeoJSON.

Extracts the 5 municipalities: Kathmandu, Lalitpur, Bhaktapur, Madhyapur Thimi, Kirtipur.
Outputs to data/derived/valley_network/boundary.geojson (EPSG:4326).
"""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
BAGMATI_PATH = ROOT / "datasets" / "external" / "boundaries" / "bagmati.geojson"
OUTPUT_DIR = ROOT / "data" / "derived" / "valley_network"
OUTPUT_PATH = OUTPUT_DIR / "boundary.geojson"

# The 5 Kathmandu Valley municipalities
VALLEY_MUNICIPALITIES = {
    "Kathmandu",
    "Lalitpur",
    "Bhaktapur",
    "Madhyapur Thimi",
    "Kirtipur",
}


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Reading {BAGMATI_PATH}...")
    gdf = gpd.read_file(BAGMATI_PATH)
    print(f"Total features: {len(gdf)}")
    print(f"Columns: {list(gdf.columns)}")

    # Filter for the 5 valley municipalities
    mask = gdf["GaPa_NaPa"].isin(VALLEY_MUNICIPALITIES)
    valley_gdf = gdf[mask].copy()

    print(f"Found {len(valley_gdf)} matching features:")
    for _, row in valley_gdf.iterrows():
        area_km2 = row.geometry.area * 111.32 * 111.32  # rough deg^2 to km^2 at equator
        print(f"  - {row['GaPa_NaPa']} ({row['DISTRICT']}) Type: {row['Type_GN']} ~{area_km2:.1f} km²")

    if len(valley_gdf) != 5:
        raise ValueError(f"Expected 5 municipalities, found {len(valley_gdf)}")

    # Dissolve into single geometry for the valley boundary
    valley_boundary = valley_gdf.dissolve()
    valley_boundary = valley_boundary.reset_index(drop=True)
    valley_boundary["name"] = "Kathmandu Valley"
    valley_boundary["municipalities"] = ", ".join(sorted(VALLEY_MUNICIPALITIES))
    valley_boundary["area_km2"] = valley_boundary.geometry.area * 111.32 * 111.32  # rough estimate

    # Ensure CRS is EPSG:4326
    valley_boundary = valley_boundary.set_crs("EPSG:4326")

    # Save
    valley_boundary.to_file(OUTPUT_PATH, driver="GeoJSON")
    print(f"Saved valley boundary to {OUTPUT_PATH}")
    print(f"Boundary area: ~{valley_boundary.geometry.area.values[0] * 111.32 * 111.32:.1f} km²")
    print(f"CRS: {valley_boundary.crs}")
    print(f"Bounds: {valley_boundary.total_bounds}")


if __name__ == "__main__":
    main()