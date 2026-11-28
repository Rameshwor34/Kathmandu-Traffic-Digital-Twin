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

This is a planned skeleton. Only the items marked with content below
contain files; every other directory holds only an empty `.gitkeep`
placeholder.

- `configs/`: five YAML files (`network`, `demand`, `forecasting`,
  `perception`, `control`). They record intended parameters. Most values
  are unset or marked not calibrated, and none are results.
- `src/traffic_twin/`: Python package, including safe YAML config loading
  and consistency validation in `traffic_twin.config`.
- `tests/`: package import and config loading/validation tests.
- `datasets/`: `metadata/` holds the dataset manifest. `external/`
  holds downloaded third-party data and is ignored by `.gitignore`.
  `processed/` holds only a placeholder. A `raw/` directory (also
  ignored) will be created when raw data exists.
- Placeholder directories with no content yet: `digital_twin/`,
  `docs/`, `experiments/`, `forecasting/`, `geospatial/`, `perception/`,
  `reinforcement_learning/`, `research/`, `scripts/`, `simulation/`.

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
- Pyogrio 0.13.0 is installed, but its native extension is blocked by
  Windows Application Control and reports that GDAL could not be found.
  GeoPackage/GeoJSON export is therefore not currently verified.
- `traffic_twin.config` safely loads YAML, detects duplicate keys,
  validates schema/domain constraints, constrains project-relative paths,
  and checks references and interval consistency across all five configs.
- The project test suite passes: 20 tests. On this host, pytest needs a
  project-local temp directory to avoid a Windows temp-cleanup access
  error; see [docs/PROGRESS.md](docs/PROGRESS.md) for the exact command.
- Kathmandu Metropolitan City is configured as a 49.475 km² municipal
  graph-QA pilot, not as the full Valley. Its boundary is checksum-pinned
  in the metadata manifest. A bounded extraction from the pinned Geofabrik
  Nepal PBF produced 15,090 nodes and 38,158 directed edges; graph round-trip
  verification passed. This is mapping coverage, not calibrated traffic data.
  SUMO and demand calibration remain unimplemented.
  The next milestones are in [docs/PROGRESS.md](docs/PROGRESS.md), with
  boundary tradeoffs in [docs/study-area-review.md](docs/study-area-review.md).

Earlier environment and dataset checks recorded in the initial project
setup have not all been repeated in this checkout audit. In particular,
the Vehicles Nepal manifest describes image crops, not source video,
and its license and current upstream availability still require review.

### Not yet implemented

OSM road-network extraction, SUMO simulation, traffic demand estimation,
computer-vision observation, forecasting models, signal-control agents,
and the GIS/3D interface remain unimplemented. Importing OSMnx has been
tested; extracting a network with it has not.
