# DECISIONS

Binding architecture decisions for the F8 Kathmandu Traffic Digital Twin.
`docs/PROGRESS.md` remains the unit-level progress ledger; this file records
the durable decisions behind it.

## CRS and coordinate transforms

- 2026-12-07: Source coordinates are EPSG:4326 (WGS84). The project CRS for
  SUMO and Unity is EPSG:32645 (UTM zone 45N, Kathmandu Valley), per
  `configs/network/network.yaml`. Implemented in `src/traffic_twin/coords.py`
  (M1-U1, commit `89e0ac5`) with round-trip tests (error <= 0.01 m) and an
  honest sumolib cross-check that skips while SUMO is absent.
- SUMO `netOffset` and the Unity origin are NOT yet recorded: SUMO and Unity
  are not installed on this machine (see below). Record both in this file,
  with the exact transform, before M4 (SUMO conversion) and M9 (Unity).

## Geography scope

- 2026-12-08: Active scope is the Kathmandu Metropolitan City municipal pilot
  (~49.475 km2, OSM relation `12394677`), approved as a stage toward the full
  valley (M1-U3b, commits `04b98df`/`ebd4d8f`/`a5f1ed2`). The AOI is
  parameterized in `configs/network/network.yaml` (boundary path, geometry
  CRS, `buffer_metres`); nothing downstream may hardcode KMC.
- Full Kathmandu Valley boundary: NOT yet located (non-blocking open task in
  `docs/study-area-review.md`). No KVDA/RSLUP vector boundary has been
  identified; do not fabricate one.

## Identifiers

- 2026-12-07: Stable IDs use `f8:<kind>:<source>:<native>`; per-network
  `idmap.csv` writer/reader in `src/traffic_twin/stable_ids.py` (M1-U2,
  `4f4e599`). Tiling scheme in `src/traffic_twin/tiling.py` (M1-U3, `01eea2a`).

## Traffic side and vehicle mix

- Nepal drives on the left. SUMO `netconvert` MUST be run with left-hand
  handling once SUMO is installed, and verified on a sample junction
  (priorities, turn connections) before any full-valley conversion.
  Status: PENDING SUMO installation (GATE, see below). No conversion has been
  validated by SUMO yet; all SUMO runtime results remain `NOT_RUN`.
- Vehicle types must reflect the local mix (motorcycles dominant, cars,
  micro-buses/tempos, buses, trucks, bicycles, pedestrians). The sublane
  lateral model for motorcycles has NOT been evaluated or chosen yet;
  record the choice and justification here before M6 (demand).

## Tool pins

- Python 3.12.10 (CPython, Windows). Project venv `.venv`; global Python has
  none of the geospatial stack. Verified 2026-12-10 in this checkout:
  osmnx 2.2.0, networkx 3.7, geopandas 1.2.0, shapely 2.2.0, pyproj 3.8.0,
  pytest 9.2.0; `pip check` clean.
- SUMO: NOT installed (`SUMO_HOME` unset; `sumo`/`netconvert`/`duarouter`
  absent; `traci`/`sumolib` not importable). Installation is a GATE item.
  Pin the exact SUMO version here when installed.
- Unity/HDRP: NOT installed (no editor under
  `C:\Program Files\Unity\Hub\Editor`). Installation is a GATE item.
  Pin the exact Unity editor and HDRP package versions here when installed.
  GPU budget (RTX 5060 Laptop, ~8 GB VRAM, 16 GB RAM) must be checked before
  choosing LOD/texture/draw-distance settings; record measured frame times.

## Simulation authority and protocol

- SUMO is the single authoritative traffic simulation engine; Python + TraCI
  is the orchestration layer; Unity is a read-only rendering client and must
  never fabricate or independently simulate traffic.
- SUMO-to-Unity protocol (versioned, schema under `protocol/`) is NOT yet
  designed (M8). No transport/payload choice has been made. Do not treat any
  placeholder as a decision.

## Data and licensing decisions

- Vehicles Nepal: license `none_declared`, status `UNREVIEWED`; images are
  git-ignored, not redistributed, not trained on; privacy review (plates/
  faces) pending. See `docs/LICENSE_REVIEW.md`. Privacy rule for the whole
  project: no face or number-plate recognition; observation data is aggregate
  counts only.
- The GitHub repository stays PRIVATE. Public release is blocked until the
  owner completes the dataset licence and privacy review tracked in
  `docs/LICENSE_REVIEW.md`.

## Storage decisions

- Git holds code, configs, schemas, docs, small processed samples, manifests
  and checkpoints only. Large binaries live in an external asset store and
  are tracked only via `assets/MANIFEST.csv` (see `docs/STORAGE_BUDGET.md`).
- The 50-60 GB figure is a long-term content goal, not a download target.
  Nothing bulk is downloaded speculatively; only meaningful content counts
  (never caches, duplicates, temp files, or build intermediates).
