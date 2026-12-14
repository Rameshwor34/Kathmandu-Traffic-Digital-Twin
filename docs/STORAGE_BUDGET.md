# STORAGE_BUDGET

> **Retired as a goal (2026-12-14, S2).** The 50-60 GB / 56 GB figures below
> are historical. Storage size is not a project goal; never generate or
> download data to fill a budget. See `docs/DECISIONS.md`, ADR 2026-12-14 (S2).

Measured on this machine, Windows PowerShell. Update every milestone with
actual measured sizes. Only meaningful content counts toward the long-term
50-60 GB content goal: source datasets, processed layers, licensed assets,
scenes, validated recordings and outputs. Caches, duplicates, temp files and
build intermediates never count.

GitHub facts: single files over 100 MB are rejected (warn above 50 MB), so
the repository holds code/configs/schemas/docs/small samples/manifests only.
Large binaries live in an external asset store (local folder outside git,
e.g. the Desktop checkout's `datasets/external/`, or a dedicated asset drive)
and are tracked only through `assets/MANIFEST.csv`; rebuild/verify them with
`scripts/fetch_assets.ps1`. Git LFS is not currently used; check quota before
any future use for modest binaries.

## Current usage (measured 2026-12-10, checkout at commit `a5f1ed2`)

| Category | Size (bytes) | Notes |
|---|---|---|
| Tracked git content (`git ls-files`, 184 files) | 1,016,986 | Code, tests, configs, docs. Largest single file ~58 KB. |
| External source data (recorded in `data/registry.yaml`) | 481,386,234 | Nepal OSM PBF 415,262,907 + Bagmati boundary 1,085,038 + Vehicles Nepal zip 65,038,289. Present in the Desktop checkout; NOT present in this Documents checkout (`datasets/external/` absent here). |
| Processed layers / scenes / recordings | 204,110,083 | MEASURED 2026-12-10 (M2-U2..M8): `data/generated/` in Desktop copy (git-ignored): OSM outputs 75,549,647 (M3) + SUMO outputs 128,560,436 (M4 nets 127,355,312 + M5 smoke 10,686 + M6 demand 394,310 + M7 TraCI 797,884 incl. frames JSONL + M8 protocol manifest 2,244). NOTE: full pilot .net.xml alone is 124.8 MB - never commit (git-ignored, tracked via conversion_manifest.json hashes only). |

Total meaningful content so far: ~0.48 GB of the 50-60 GB long-term goal
(~1%). Do not download bulk data speculatively to chase the goal.

M9 addendum (measured 2026-12-11): `data/generated/` 204,152,909 B
(SUMO outputs 128,603,262 B, incl. `protocol_m8/` 42,767 B and
`protocol_m8_unpaced/` 2,303 B manifests). Tracked viewer assets:
`viewer/` 1,461,090 B (vendored Three.js 1,302,840 B + scene JSON
134,167 B + app/html). `unity/` sources 28,985 B. Meaningful total now
~0.69 GB incl. external sources (~1.2% of the 50-60 GB goal). The goal
remains unmet by design: no bulk downloads without a milestone gate.

## Disk headroom (measured 2026-12-10)

- Drive C: 375,502,135,296 B used, 135,562,051,584 B free (~126 GiB free of
  the 512 GB SSD). Leave a safe margin; re-check before any large acquisition
  (SUMO/Unity installs, DEM rasters, licensed asset packs).

## Planned usage (no speculative downloads; acquire only at its milestone)

| Planned content | Milestone | Gate |
|---|---|---|
| SUMO install + validated valley network/demand artifacts | M4-M6 | SUMO installation GATE (see `docs/PROGRESS.md`) |
| DEM terrain, building footprints, road meshes | M12 | Licence review per asset |
| Unity project skeleton + scenes (Library/Temp/Build git-ignored) | M9-M12 | Unity installation GATE; GPU budget check first |
| Recorded frames / replay data for protocol v1 | M8 | Keep recordings small/validated; count only validated ones |

Estimated extraction-output sizes (ESTIMATE only - no real extraction output
exists yet; basis: AOI areas measured by dry-run 2026-12-10, KMC core
49.475 km2 / buffered 69.625 km2, typical GraphML edge-attribute density):

| Output | ESTIMATE | Notes |
|---|---|---|
| L1 pilot GraphML (buffered KMC) | 40,790,225 B MEASURED (M2-U2) | Was ESTIMATE 20-80 MB in M2-U1; measured inside 68,431,658 B total output dir (git-ignored, tracked via metadata hashes only) |
| L1 audit_report.json + gap_register.csv + extraction_manifest.json | audit 12,676 B + gaps 3,508 B MEASURED (M2-U2); manifest = pilot metadata.json 8,314 B MEASURED | corridors.json 27,829 B MEASURED (M2-U2) |
| L2 corridor subset GraphML | 1-10 MB per corridor | ESTIMATE |
| L3 junction subset GraphML | < 1 MB | ESTIMATE (junction inventory outputs themselves MEASURED M2-U3: junctions.json 5,849,571 B + junctions.csv 1,231,737 B for the full pilot graph) |

## M13R addendum (measured 2026-12-13, synthetic fallbacks with --allow-synthetic)

Real geodata bakers for valley AOI (5 municipalities, ~133.7 km², EPSG:32645):

| Content | Size (bytes) | Path | Notes |
|---|---|---|---|
| Valley boundary | 12,910 | `data/derived/valley_network/boundary.geojson` | 5 municipalities dissolved |
| DEM (synthetic fallback) | 1,549,445 | `data/derived/terrain_imagery_buildings/dem/dem_utm_synthetic.tif` | 30m, 656x526, float32, COG |
| DEM (4326 intermediate) | 265,886 | `data/derived/terrain_imagery_buildings/dem/dem_4326.tif` | Intermediate |
| DEM manifest | 971 | `data/derived/terrain_imagery_buildings/dem/dem_manifest.json` | SHA-256, provenance |
| Sentinel-2 (synthetic fallback) | 29,504,267 | `data/derived/terrain_imagery_buildings/sentinel/sentinel_utm_synthetic.tif` | 10m, 1967x1577, 4-band uint16, COG |
| Sentinel manifest | 1,261 | `data/derived/terrain_imagery_buildings/sentinel/sentinel_manifest.json` | SHA-256, provenance |
| Buildings (synthetic fallback) | 337,141 | `data/derived/terrain_imagery_buildings/buildings/buildings_synthetic.parquet` | 4,971 buildings, GeoParquet zstd |
| Buildings GeoJSON (synthetic) | 2,773,982 | `data/derived/terrain_imagery_buildings/buildings/buildings_synthetic.geojson` | Human-readable |
| Buildings manifest | 1,699 | `data/derived/terrain_imagery_buildings/buildings/buildings_manifest.json` | SHA-256, height coverage |
| **Total M13R synthetic fallbacks (category B)** | **~34.4 MB** | | Measured, all under `--allow-synthetic` |
| Geofabrik Nepal PBF (external) | 415,262,907 | `datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf` | 2024-11-28, SHA-256 recorded |

**Meaningful total so far (incl. M13R synthetic): ~0.73 GB of 50-60 GB goal (~1.2%).**
Real DEM/Sentinel/Buildings downloads not yet completed (network access issues).
