# F8 - Kathmandu Traffic Digital Twin

A research-oriented, data-driven urban traffic digital twin
for Kathmandu Valley, Nepal.

> **Project status: early initialization.** The goals, technology
> choices, and phases below describe the intended design. They are
> not claims of completed implementation. See the Status section for
> what has actually been verified.

## Project Goals (planned)

- Build a geospatially grounded Kathmandu Valley road network.
- Estimate heterogeneous urban traffic demand.
- Develop computer-vision-based traffic observation.
- Benchmark spatial-temporal traffic forecasting.
- Develop and evaluate adaptive traffic signal controllers.
- Build an interactive GIS and 3D digital twin.
- Produce reproducible scientific experiments.

## Planned Technology Stack

These are the candidate tools for each component. Being listed here
does not mean a tool is installed or tested; see Status.

### Geospatial
- OSMnx
- NetworkX
- GeoPandas
- SUMO

### Computer Vision
- YOLO
- ByteTrack
- OpenCV

### Forecasting
- PyTorch
- PyTorch Geometric
- ARIMA
- LSTM
- DCRNN

### Reinforcement Learning
- Stable-Baselines3
- SUMO-RL
- TraCI

### Visualization
- FastAPI
- Deck.gl
- Three.js
- Plotly

## Research Principles

1. Preserve data provenance.
2. Distinguish observed and synthetic traffic demand.
3. Establish strong classical baselines.
4. Use reproducible experiments.
5. Report statistical uncertainty.
6. Respect privacy in traffic footage.
7. Document simulation limitations.

## Project Phases (planned)

- Phase I: Research-grade foundational prototype.
- Phase II: Valley-scale expansion and research validation.

## Setup (Windows PowerShell)

Tested only on the development machine: Windows, Python 3.12.10
(CPython), project virtual environment `.venv`. A fresh-machine install
has not been tested.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest
```

- `requirements.txt`: direct runtime dependencies (geospatial subset
  only), pinned.
- `requirements-dev.txt`: adds `pytest`.
- `requirements-lock.txt`: full `pip freeze` snapshot of the development
  environment. Windows-specific, not a portable lock file.
- The package in `src/traffic_twin` is not installed. `pytest.ini` puts
  `src` on the import path for tests only.

## Repository Layout

This is an early-stage prototype. The entries below describe current
repository contents; planned functionality is identified separately from
verified implementation.

- `configs/`: five YAML files (`network`, `demand`, `forecasting`,
  `perception`, `control`). They record intended parameters. Most values
  are unset or marked not calibrated, and none are results.
- `src/traffic_twin/`: Python package, including safe YAML config loading,
  consistency validation, OSM road-policy evaluation, graph QA, and OSM
  preflight/reporting.
- `tests/`: config, synthetic OSM extraction/policy, preflight/reporting, and
  road-graph QA tests.
- `datasets/`: `metadata/` holds the dataset manifest. `external/`
  holds downloaded third-party data and is ignored by `.gitignore`.
  `processed/` holds only a placeholder. A `raw/` directory (also
  ignored) will be created when raw data exists.
- The extraction implementation is in `scripts/`; `docs/` contains project
  progress and study-area review material. Other directories may still
  contain placeholders.

## External Datasets

Datasets are kept out of Git and described by a tracked manifest in
`datasets/metadata/`.

**Vehicles Nepal** (`datasets/metadata/vehicles-nepal.yaml`)

- Source: github.com/sdevkota007/vehicles-nepal-dataset, downloaded with
  a shallow `git clone`. Commit, archive SHA256, and counts are in the
  manifest.
- Contents: 4,797 JPEG crops of vehicles in two class folders
  (1,823 two-wheelers, 2,974 four-wheelers). Per the upstream README, the
  crops were cut from 30 Kathmandu traffic videos. No bounding boxes, no
  full frames, no counts, no timestamps, no camera locations.
- License: none declared upstream. Do not redistribute the images or
  publish derived data without the author's permission.
- Use: image classification only. It is not traffic-demand ground truth.
- Privacy review (plate and face legibility): pending.

## Status

### Verified in the current checkout

- Windows Python 3.12.10 is available in `.venv`; `pip check` passes.
- OSMnx 2.2.0, NetworkX 3.7, GeoPandas 1.2.0, Shapely 2.2.0, and
  PyProj 3.8.0 import successfully.
- Pyogrio 0.13.0 imports successfully in the current environment; its GDAL
  version query reports 3.12.4 and driver enumeration succeeds. A real
  GeoPackage/GeoJSON export has not been validated.
- `traffic_twin.config` safely loads YAML, detects duplicate keys,
  validates schema/domain constraints, constrains project-relative paths,
  checks references and interval consistency across all five configs, and
  validates the `kathmandu_mixed_motor_vehicle_v1` network-policy
  configuration (`network_type: motor_vehicle`, `simplify: true`,
  `retain_all: true`, `truncate_by_edge: true`, and required
  `preserve_access_tags`).
- `traffic_twin.network.road_policy` implements deterministic road-tag
  evaluation (`kathmandu_mixed_motor_vehicle_v1`), separating general
  physical road-graph membership from general, vehicle-specific, and
  conditional access tags (`access`, `vehicle`, `motor_vehicle`, `motorcar`,
  `motorcycle`, `moped`, `bus`, `psv`, `hgv`, `goods`, and `:conditional`
  tags).
- `traffic_twin.network.qa.analyze_road_graph` provides non-mutating
  integrity, spatial, connectivity, attribute-completeness, and access-policy
  QA for NetworkX/OSMnx graphs. Boundary-crossing edges are reported
  separately from edges entirely outside the study area; parallel directed
  edges are retained and are not treated as defects.
- `scripts/osm_preflight.py` verifies pinned input/configuration metadata and
  writes JSON/Markdown readiness reports. It hashes the PBF but never parses
  or extracts it. It also validates required configuration fields and both
  configured CRS values, and reports missing versus mismatched checksum pins
  distinctly. Optional `--graphml` runs QA on the explicitly supplied
  existing graph; extraction remains `NOT_RUN`. Exit codes: `0` ready or
  warning, `2` preflight failure, `3` supplied graph failed QA.
- The implemented preflight was run against the local PBF and municipal
  boundary using filesystem metadata and checksums only: PBF MD5
  `4f0ff4792fa5af080d25efc65c215ab2`, PBF SHA-256
  `0e55f240fc4efb092639398af56930a077b4134d30e48967fc4376f8b3835fa1`,
  boundary SHA-256
  `f09aff92d41f0f0038136c30750722b054621a79e5519235699ee5add57c20ec`,
  and measured area 49.474625 km² in EPSG:32645. Preflight status was
  `WARNING` solely because total extraction space cannot be estimated without
  scanning the PBF. No PBF records or node/way counts were read, no extraction
  ran, and no current graph QA was performed.
- See [docs/osm-preflight-and-graph-qa.md](docs/osm-preflight-and-graph-qa.md)
  for report semantics, graph QA coverage, and the command-line workflow.
- Current verification: **51 focused preflight/graph-QA tests passed** and
  **219 full-suite tests passed** using synthetic fixtures and existing
  regression tests. No extraction was run. To reproduce on Windows while
  keeping pytest's temporary data outside the repository:

  ```powershell
  $testTemp = Join-Path $env:TEMP ('kttd-pytest-' + [guid]::NewGuid().ToString())
  if (Test-Path $testTemp) { throw "Refusing to reuse an existing test directory" }
  $env:PYTHONDONTWRITEBYTECODE = '1'
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testTemp
  ```

- Kathmandu Metropolitan City is a checksum-pinned 49.475 km² municipal
  graph-QA pilot (OSM relation `12394677`), not the full Valley. Earlier
  local artifacts and prior road-policy audit figures (10,589 source highway
  ways: 8,282 included, 2,307 excluded; plus earlier `drive` 15,090 / 38,158 /
  23, policy-validation 13,026 / 31,451 / 20, and control-node-validation
  13,035 / 31,461 / 29 counts) come from prior configurations and audits. They
  are not interchangeable, no graph is declared authoritative, and they are
  not evidence that a real PBF extraction has been completed with the current
  pipeline.
- `scripts/extract_osm_pilot.py` implements safe, complete-geometry OSM pilot
  extraction and is covered by synthetic tests:
  - Global node-location indexing across the source PBF (using PyOsmium
    `sparse_file_array` in the CLI `--worker` subprocess, or
    `sparse_mem_array` for direct in-memory callers) rather than a bounded
    municipal buffer.
  - Complete-geometry validation: every candidate `highway` way must have all
    node references resolved with valid finite coordinates before geometry
    construction; partial geometry is never used to conclude a way is outside
    the study area, and missing/invalid coordinates or invalid geometries
    cause conservative extraction failure (`PilotExtractionError`) with
    diagnostics identifying affected way IDs and reference counts.
  - Policy-filtered OSM XML generation, traffic-signal node preservation, and
    GraphML export with post-reload round-trip validation (IDs, directed
    multigraph keys, signal tags, policy/access tags, geometry, lanes, and
    speed tags).
  - Transactional staged publication: completion manifest and SHA-256 hashes
    (source PBF pre/post checks, boundary, config, script, and output
    artifacts) are verified in a sibling staging directory before a
    same-volume rename to a non-existent `--output-dir`, then verified again at
    the destination.
  - Subprocess worker lifecycle: the CLI runs `--worker` with a 900-second
    timeout, confirms worker termination before ownership-guarded
    (`.traffic-twin-run-id`) scratch/staging cleanup, and preserves verified
    completed output if post-publication cleanup fails.
- Evidence and safety limits:
  - No real Nepal PBF scan or extraction has been performed during the
    synthetic implementation and test phase; no actual PBF-derived node count,
    way count, road graph, or empirical validation is claimed.
  - Source PBF pre/post hashing detects ordinary changes across a run, not
    transient modifications restored between checks. Manifest verification does
    not guarantee power-loss durability, and run-marker ownership checks
    mitigate rather than eliminate directory/marker replacement TOCTOU races.
- The extraction command requires an explicit new `--output-dir`; an existing
  output path is rejected. Supply the pinned PBF with `--pbf` when it is not
  at the default snapshot path (`datasets/external/osm/kathmandu-metropolitan-pilot/nepal-latest.osm.pbf`).
  The extraction does not download the PBF.
- The reproducible extraction contract, module responsibilities and the
  guarantees of each pipeline stage are in
  [docs/extraction-pipeline.md](docs/extraction-pipeline.md).
- Road-network analytics (connectivity, topology, centrality, spatial coverage,
  control inventory, access metadata, deterministic reports) are described in
  [docs/network-analytics.md](docs/network-analytics.md). No analytics have been
  run against a real extracted graph.
- The SUMO conversion and simulation foundation is described in
  [docs/sumo-conversion.md](docs/sumo-conversion.md). SUMO is not installed, so no
  network has been validated by SUMO and no simulation has been run; every
  runtime result is `NOT_RUN`.
- The next milestones and evidence qualifications are in
  [docs/PROGRESS.md](docs/PROGRESS.md), with boundary tradeoffs in
  [docs/study-area-review.md](docs/study-area-review.md).

Earlier environment and dataset checks recorded in the initial project
setup have not all been repeated in this checkout audit. In particular,
the Vehicles Nepal manifest describes image crops (not valid traffic-demand
ground truth); suitable Kaggle traffic video data is the preferred future
direction for video-based vehicle analysis, subject to separate license and
privacy review.

### Not yet implemented

A completed real-PBF parsing/extraction, graph QA against a current
extraction, an empirically validated road graph, calibrated traffic demand,
validated traffic-flow ground truth, SUMO
conversion/simulation/calibration, computer-vision vehicle detection
integrated into the twin, forecasting models, reinforcement-learning traffic
signal control, live sensor/traffic-feed integration, and the GIS/3D
interface remain unimplemented.
