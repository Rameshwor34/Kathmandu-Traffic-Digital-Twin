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
- `src/traffic_twin/`: package stub (empty `__init__.py` files only).
- `tests/`: one import test for the package stub.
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

### Verified so far

- Development environment: Windows, PowerShell, Python virtual
  environment (`.venv`).
- Geospatial Python dependencies installed; `pip check` passed.
- Functional tests passed for GeoPandas with Pyogrio (GeoJSON and
  GeoPackage read/write), CRS transformation, Shapely, NetworkX, and
  importing OSMnx.
- `.gitignore` rules tested on representative paths: raw data, model
  artifacts, and generated simulation outputs are ignored; authored
  SUMO network, route, and configuration files remain trackable.
- Package stub `src/traffic_twin` imports under pytest (2 tests passed,
  pytest 9.2.0). Importing it outside pytest does not work yet.
- The five `configs/*.yaml` files parse with PyYAML and their
  cross-references to other config files resolve.
- Requirements files are consistent with the installed environment
  (`pip install --dry-run` and `pip check`). A fresh-machine install has
  not been tested.
- Vehicles Nepal dataset downloaded, extracted, and checked: 4,797
  images decode, class counts match the upstream README.

### Not yet implemented

Everything listed under Project Goals, in particular: OSM road-network
extraction, SUMO simulation, traffic demand estimation, computer-vision
observation, forecasting models, signal-control agents, and the GIS/3D
interface. Importing OSMnx has been tested; extracting a network with
it has not.
