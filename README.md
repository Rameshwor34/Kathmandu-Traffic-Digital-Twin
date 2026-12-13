# Kathmandu Traffic Digital Twin (KTDT)

A research-oriented, data-driven urban traffic digital twin for Kathmandu Valley, Nepal.

> **Project status: M13R complete — real geodata foundation established.** The Kathmandu Valley AOI (5 municipalities, ~133.7 km², EPSG:32645) now has authoritative real-world DEM (GLO-30), Sentinel-2 L2A imagery, and OSM buildings. All 15 M13R validation tests pass; full test suite 1048 passed, 10 skipped. Build pipeline idempotent.

## Project Goals

- Build a geospatially grounded Kathmandu Valley road network (✅ M11: 5-municipality valley network extracted)
- Estimate heterogeneous urban traffic demand (✅ M12: demand & simulation configs)
- Develop computer-vision-based traffic observation (📋 M15+)
- Benchmark spatial-temporal traffic forecasting (📋 M17+)
- Develop and evaluate adaptive traffic signal controllers (📋 M17+)
- Build an interactive GIS and 3D digital twin (📋 M14+)
- Produce reproducible scientific experiments (✅ M10–M13: config, preflight, QA, storage manifest)

## Technology Stack (verified in `.venv`)

### Geospatial
- OSMnx 2.2.0, NetworkX 3.7, GeoPandas 1.2.0, Shapely 2.2.0, PyProj 3.8.0
- pyosmium (OSM PBF parsing), rasterio 1.4.3 (COG handling), pyproj
- SUMO 1.29.0 (netconvert validated in pipeline)

### Computer Vision
- YOLO, ByteTrack, OpenCV (📋 pending integration)

### Forecasting / ML
- PyTorch, PyTorch Geometric, ARIMA, LSTM, DCRNN (📋 M18)

### Reinforcement Learning
- Stable-Baselines3, SUMO-RL, TraCI (📋 M18)

### Visualization / 3D
- Unity 2022.3.62f3 LTS (URP), FastAPI, Deck.gl, Three.js, Plotly (📋 M14+)

## Research Principles (enforced in pipeline)

1. **Preserve data provenance** — every artifact has SHA-256, source URL, licence, date in `data/MANIFEST.sha256`
2. **Distinguish observed and synthetic traffic demand** — configs mark calibration status explicitly
3. **Establish strong classical baselines** — before ML/RL
4. **Use reproducible experiments** — deterministic seeds, pinned dependencies, manifest-gated builds
5. **Report statistical uncertainty** — confidence intervals, not point estimates
6. **Respect privacy in traffic footage** — plate/face blur required before publish
7. **Document simulation limitations** — every report carries standing limitations section

## Project Phases & Milestone Status

| Phase | Milestone | Status | Description |
|-------|-----------|--------|-------------|
| **I** | M10: Config & Preflight | ✅ Done | YAML config system, OSM preflight, road-graph QA, storage manifest |
| | M11: Valley Network | ✅ Done | 5-municipality AOI (Kathmandu, Lalitpur, Bhaktapur, Madhyapur Thimi, Kirtipur), SUMO net, GraphML |
| | M12: Demand & Sims | ✅ Done | OD matrices, SUMO route/simulation configs, scenario matrix |
| | **M13: Terrain/Imagery/Buildings** | ✅ **Done (M13R)** | **Real GLO-30 DEM, Sentinel-2 L2A (4 bands), OSM buildings (22,912)** |
| | M14: Unity World | 📋 Pending | Editor bakers, terrain/imagery/building layers, URP scene |
| | M15: Unity Vehicle Layer | 📋 Pending | Instanced rendering, live client in editor |
| | M16: Replay Bake | 📋 Pending | .ktdt baker per REPLAY_FORMAT.md |
| **II** | M17: Scenario Sweeps | 📋 Pending | Controllers × demand × seeds, category D |
| | M18: ML Layer | 📋 Pending | GNN/RL training, categories E |
| | M19: Cinematic Renders | 📋 Pending | 4K Recorder captures, category I |

## Quick Start (Windows PowerShell)

```powershell
# Prerequisites: Python 3.12, Git, 3 GB free for downloads
git clone https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin.git
cd Kathmandu-Traffic-Digital-Twin

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt

# Verify environment
python -c "import osmnx, rasterio, pyosmium, geopandas; print('OK')"

# Run full test suite (uses temp dir outside repo)
$testTemp = Join-Path $env:TEMP ('kttd-pytest-' + [guid]::NewGuid().ToString())
if (Test-Path $testTemp) { throw "Refusing to reuse an existing test directory" }
$env:PYTHONDONTWRITEBYTECODE = '1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testTemp

# Build all stages up to M13 (downloads ~2 GB real data)
$env:PROJ_DATA = ".\.venv\Lib\site-packages\rasterio\proj_data"
.\.venv\Scripts\python -m ktdt.build_all --target-gb 56 --allow-synthetic
```

## Repository Layout

```
├── configs/                    # 5 YAML configs (network, demand, forecasting, perception, control)
├── src/
│   ├── ktdt/                   # Build pipeline (build_all.py, audit.py, bake_replay.py)
│   └── traffic_twin/           # Core package (config, network, qa, preflight)
├── scripts/
│   ├── bake_dem_real.py        # GLO-30 DEM downloader (✅ REAL)
│   ├── bake_sentinel_real.py   # Sentinel-2 L2A downloader (✅ REAL)
│   ├── bake_buildings_real.py  # OSM buildings extractor (✅ REAL)
│   ├── create_alignment_overlay.py  # 2×2 verification plot + control points
│   ├── storage_report.py       # Real/synthetic/cache breakdown
│   ├── extract_osm_pilot.py    # Valley network extractor (M11)
│   └── osm_preflight.py        # Preflight checks
├── data/
│   ├── derived/
│   │   ├── valley_network/     # M11: boundary.geojson, graph.graphml, SUMO net
│   │   ├── terrain_imagery_buildings/
│   │   │   ├── dem/            # dem_utm.tif (REAL, 30m, EPSG:32645)
│   │   │   ├── sentinel/       # sentinel_utm.tif (REAL, 10m, 4 bands)
│   │   │   └── buildings/      # buildings.parquet (REAL, 22,912 features)
│   │   └── demand_and_sims/    # M12: OD matrices, SUMO routes
│   └── MANIFEST.sha256         # Provenance manifest (all artifacts)
├── datasets/external/osm/.../nepal-latest.osm.pbf  # 415 MB (gitignored)
├── docs/
│   ├── CHECKPOINT.md           # Canonical milestone log
│   ├── STORAGE_REPORT.md       # Real/synthetic/cache breakdown
│   ├── PROGRESS.md             # Milestone tracker
│   └── *.md                    # Technical docs (extraction, analytics, SUMO, etc.)
├── tests/
│   ├── test_m13r_geodata.py    # 15 M13R validation tests (✅ all pass)
│   └── ...                     # 1043 other tests
├── requirements.txt / requirements-dev.txt / requirements-lock.txt
└── pytest.ini
```

## External Datasets (tracked in manifest, not committed)

| Dataset | Source | Size | Status |
|---------|--------|------|--------|
| **GLO-30 DEM** | Copernicus (AWS/Planetary Computer) | 518 MB (12 tiles) | ✅ REAL — mosaicked & clipped to AOI |
| **Sentinel-2 L2A** | Earth Search (AWS) | ~1.2 GB (3 scenes) | ✅ REAL — B02/B03/B04/B08, 10m, post-monsoon |
| **OSM Nepal PBF** | Geofabrik | 415 MB | ✅ REAL — buildings extracted (22,912) |
| **Valley Boundary** | localboundaries.oknp.org (Bagmati 5-muni union) | 12 KB | ✅ Pinned SHA-256 |
| **Vehicles Nepal** | github.com/sdevkota007/vehicles-nepal-dataset | 4,797 crops | 📋 Classification only (not demand ground truth) |

All real artifacts carry SHA-256, source URL, licence, acquisition date in `data/MANIFEST.sha256` and per-stage `*_manifest.json`.

## M13R: Real Geodata Foundation (COMPLETED)

### DEM — GLO-30 Copernicus (Surface Model, EGM2008)
- **Source**: `https://data.cosmic.esa.int/Copernicus_DSM_COG_10_N{lat}_00_E{lon}_00_DEM/...`
- **Tiles**: 12 (N27E085–N28E086), 30m, float32, EGM2008 vertical datum
- **Output**: `data/derived/terrain_imagery_buildings/dem/dem_utm.tif` (1.06 MB COG, EPSG:32645)
- **SHA-256**: `1ef6be7f299317cc724664fd24028f18a485991f9fe4b25c6e317dbd7302e904`
- **Note**: Surface model (includes buildings/vegetation), not bare earth. Never silently altered.

### Sentinel-2 L2A — Post-Monsoon 2023
- **Source**: Earth Search STAC (AWS), `planetary_computer.sign()` fallback
- **Scenes**: S2B_45RUK_20231121, S2A_45RTK_20231126, S2A_45RUK_20231126
- **Bands**: B02 (blue), B03 (green), B04 (red), B08 (nir08) — native 10m, no downsampling
- **Cloud filter**: SCL judged inside AOI, ≤10% cloud
- **Output**: `data/derived/terrain_imagery_buildings/sentinel/sentinel_utm.tif` (6.1 MB COG, 4-band uint16)
- **SHA-256**: `1743938302f237c9cda5a98f7c02a838bbdc2197fac75c4ef135a9c8a643ae0c`
- **Scale/offset**: Read from metadata, applied exactly once.

### OSM Buildings — Geofabrik Nepal PBF
- **Source**: `https://download.geofabrik.de/asia/nepal/nepal-latest.osm.pbf` (SHA-256: `0e55f240fc4efb092639398af56930a077b4134d30e48967fc4376f8b3835fa1`)
- **Extractor**: pyosmium single-pass with `NodeLocationsForWays` + `sparse_file_array` index
- **Filter**: `building=*` ways clipped to valley boundary (5 municipalities)
- **Output**: `data/derived/terrain_imagery_buildings/buildings/buildings.parquet` (1.56 MB, 22,912 features)
- **Heights**: Raw `height` and `building:levels` kept nullable. Added `render_height_m` + `height_source`:
  - `osm_height` (0), `levels_x3` (0), `class_default` (22,908), `global_default` (4)
- **Types**: `yes` (22,640), `house` (199), `residential` (40), `school` (22), `construction` (6), `hut` (2), `ruins` (2), `detached` (1)

### Alignment Verification
- All layers verified in **EPSG:32645** with control points
- Overlay script: `scripts/create_alignment_overlay.py` → 2×2 plot + GeoJSON control points
- DEM (30m), Sentinel-2 (10m), buildings, roads — shared bounds, CRS, no resampling drift

### Safety & Reproducibility
- `--allow-synthetic` **off by default** — synthetic fallbacks write to `*_synthetic.*` paths only
- Downloads to temp → validate (SHA-256, bounds, CRS) → atomic move
- Unit tests use local fixtures only, no network
- `build_all` idempotent: second run shows `[cached] terrain_imagery_buildings (M13)`

## Verified Test Status

```
# M13R specific (15 tests)
tests/test_m13r_geodata.py .......... 15 passed

# Full suite
========================= 1048 passed, 10 skipped in ~300s =========================
```

Key test categories:
- Config loading & validation (5 YAMLs, cross-ref checks)
- OSM preflight & road-graph QA (integrity, spatial, connectivity, access)
- Extraction pipeline (synthetic fixtures, complete-geometry validation)
- M13R geodata (DEM/Sentinel/buildings manifests, CLI help, resolution, CRS)
- Analytics contracts (connectivity, centrality, topology, vulnerability, control)

## Build Pipeline (`python -m ktdt.build_all`)

Stages (dependency-ordered, resumable, manifest-gated):

| Stage | Target | Key Outputs |
|-------|--------|-------------|
| M10 | storage_report, sumo_verify, protocol_goldens | `data/MANIFEST.sha256`, `docs/STORAGE_REPORT.md` |
| M11 | valley_network | `data/derived/valley_network/` (boundary, GraphML, SUMO net) |
| M12 | demand_and_sims | `data/derived/demand_and_sims/` (OD, routes, scenarios) |
| **M13** | **terrain_imagery_buildings** | **dem_utm.tif, sentinel_utm.tif, buildings.parquet** |
| M14 | unity_world | 📋 Unity editor bakers (terrain, imagery, buildings) |
| M15 | unity_vehicle_layer | 📋 Instanced rendering + live client |
| M16 | replay_bake | 📋 .ktdt baker (per REPLAY_FORMAT.md) |
| M17 | scenario_sweeps | 📋 Controllers × demand × seeds |
| M18 | ml_layer | 📋 GNN/RL training |
| M19 | cinematic_renders | 📋 4K Recorder captures |

Run:
```powershell
$env:PROJ_DATA = ".\.venv\Lib\site-packages\rasterio\proj_data"
.\.venv\Scripts\python -m ktdt.build_all --target-gb 56 --allow-synthetic
# Second run → [cached] terrain_imagery_buildings (M13)
```

## Documentation Index

| Document | Purpose |
|----------|---------|
| `docs/CHECKPOINT.md` | Canonical milestone log (M10–M19) |
| `docs/PROGRESS.md` | Detailed milestone tracker with evidence |
| `docs/STORAGE_REPORT.md` | Real/synthetic/cache size breakdown |
| `docs/extraction-pipeline.md` | Reproducible extraction contract |
| `docs/network-analytics.md` | Road-graph analytics (connectivity, centrality, etc.) |
| `docs/sumo-conversion.md` | SUMO netconvert, simulation foundation |
| `docs/osm-preflight-and-graph-qa.md` | Preflight/Graph QA semantics |
| `docs/study-area-review.md` | Boundary tradeoffs (pilot vs valley) |

## Contributing

1. Fork → feature branch → PR to `main`
2. `pytest` must pass (1048+ tests)
3. `build_all` must succeed for affected stages
4. New real data: update `data/MANIFEST.sha256` via `storage_report.py`
5. No force-push; linear history on `main`

## License

Project code: MIT. Data artifacts: per-source licences (OSM ODbL, Copernicus, Sentinel-2, Geofabrik). See `data/MANIFEST.sha256` for per-file licences.

## Citation

If you use this digital twin foundation in research, please cite the repository and the upstream data sources (Copernicus GLO-30, ESA Sentinel-2, OpenStreetMap contributors).