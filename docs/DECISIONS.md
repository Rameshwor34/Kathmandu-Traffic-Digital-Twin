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
  lateral model for motorcycles decision is recorded in ADR 2026-12-10 (M6)
  below; bicycles/pedestrians are not part of the M6 motorized demand
  scenarios (schema SUPPORTED_VCLASSES has no bicycle class).

## Tool pins

- Python 3.12.10 (CPython, Windows). Project venv `.venv`; global Python has
  none of the geospatial stack. Verified 2026-12-10 in this checkout:
  osmnx 2.2.0, networkx 3.7, geopandas 1.2.0, shapely 2.2.0, pyproj 3.8.0,
  pytest 9.2.0; `pip check` clean.
- SUMO: 1.29.0, installed 2026-12-10 (M4, owner GATE approval by instruction
  to proceed) as pip package `eclipse-sumo==1.29.0` (plus `sumo-data`)
  into the project `.venv`; pinned in `requirements-dev.txt`. Binaries at
  `.venv/Scripts/netconvert.exe` / `sumo.exe`; SUMO_HOME for TraCI =
  `.venv/Lib/site-packages/sumo` (tools/ append). `netconvert --version`
  and traci/sumolib imports verified this session.
- Unity/HDRP: NOT installed (no editor under
  `C:\Program Files\Unity\Hub\Editor`). Installation is a GATE item.
  Pin the exact Unity editor and HDRP package versions here when installed.
  GPU budget (RTX 5060 Laptop, ~8 GB VRAM, 16 GB RAM) must be checked before
  choosing LOD/texture/draw-distance settings; record measured frame times.

## Simulation authority and protocol

- SUMO is the single authoritative traffic simulation engine; Python + TraCI
  is the orchestration layer; Unity is a read-only rendering client and must
  never fabricate or independently simulate traffic.
- SUMO-to-Unity protocol v1 designed at M8 (ADR 2026-12-10 (M8) below;
  `protocol/README.md`): TCP, length-prefixed JSON, EPSG:32645 wire
  coordinates. Transport/payload choices are recorded there with rejected
  alternatives; the Unity client implementation remains M9 (gated).

## Data and licensing decisions

- Vehicles Nepal: license `none_declared`, status `UNREVIEWED`; images are
  git-ignored, not redistributed, not trained on; privacy review (plates/
  faces) pending. See `docs/LICENSE_REVIEW.md`. Privacy rule for the whole
  project: no face or number-plate recognition; observation data is aggregate
  counts only.
- The original private-repository decision was superseded on 2026-12-18.
  The owner chose to keep the repository public with an eight-paper
  allowlist. GitHub visibility was rechecked on 2026-12-22. The dataset
  restrictions in [the licence review](LICENSE_REVIEW.md) remain in force.

## Storage decisions

- Git holds code, configs, schemas, docs, small processed samples, manifests
  and checkpoints only. Large binaries live in an external asset store and
  are tracked only via `assets/MANIFEST.csv` (see `docs/STORAGE_BUDGET.md`).
- The 50-60 GB figure is a long-term content goal, not a download target.
  Nothing bulk is downloaded speculatively; only meaningful content counts
  (never caches, duplicates, temp files, or build intermediates).

## ADR 2026-12-10 (M2-U1): AOI extraction contract, audit, stable edge IDs

Context: extraction readiness must be proven against the parameterized AOI
config before any Valley-scale run. Rejected: Overpass API (needs network,
non-reproducible), pyrosm as a dependency (present in the venv but NOT in
`requirements.txt`; unpinned), silent imputation of missing tags (brief
integrity rule 4).

- B1 Config contract (all new fields OPTIONAL; absent = documented default,
  so existing configs stay valid): `study_area.aoi_id` (default
  `kmc_pilot`); `osm_extraction.tier` in {L1_valley, L2_corridor,
  L3_junction} (default L1_valley); `osm_extraction.seed` int (default 42;
  reserved - extraction uses no RNG yet); `osm_extraction.output_dir`
  project-relative path inside a git-ignored tree (default
  `data/generated/osm`); `osm_extraction.source_pbf_path` (default the
  MANIFEST `osm_nepal_pbf` path); `osm_extraction.audit_tags` (default:
  lanes, maxspeed, oneway, highway, junction, traffic_signals, turn:lanes,
  access, motor_vehicle, motorcycle, bridge, tunnel, width, surface).
  Boundary source of truth stays `study_area.boundary{path,sha256}` cross-
  checked against MANIFEST.csv at dry-run; storage CRS EPSG:4326, metric
  CRS EPSG:32645 (never compute areas/lengths in 4326).
- B2 Strategy: offline only. Pinned osmium 4.3.2 (`requirements.txt`,
  verified installed) sparse node index -> policy-filtered OSM XML ->
  OSMnx 2.2.0 `graph_from_xml` on the pre-clipped extract, reusing the
  existing pilot pipeline (`scripts/extract_osm_pilot.py`,
  `extraction/` package). Memory-safe: never load the whole Valley PBF as
  dense Python objects; index/clip first. Future pre-clip with
  `osmium extract` needs owner GATE (binary not assumed present).
- B3 Tag audit: pure functions over node/edge attribute mappings report,
  per audit tag, present/missing/malformed counts and fractions for nodes
  and edges separately; malformed = present but fails a per-tag validator
  (lanes: positive int; maxspeed: parseable value; oneway: recognised
  boolean-ish string; width: positive number). A gap register (CSV) lists
  every tag/scope with missing>0 or malformed>0 plus up to 5 sorted example
  element ids. Gaps are documented, never imputed.
- B4 Outputs per run: GraphML (existing pilot output), `audit_report.json`,
  `gap_register.csv`, `extraction_manifest.json` (config SHA-256, input
  SHA-256s vs MANIFEST.csv, library versions, git commit, seed, UTC
  timestamp, node/edge/way counts). Dry-run writes only the printed plan
  (optionally one plan JSON under output_dir); it extracts nothing.
- B5 Stable IDs (forward-compat, design fixed now): existing
  `f8:<kind>:<source>:<native>` scheme stands. Edge native adds direction +
  segment index: `<osm_way_id>:<fwd|rev>:<segment_index>` (segment_index =
  0-based index along the simplified way geometry), so SUMO edges, graph
  edges and Unity objects join via `idmap.csv`. Junction native = OSM node
  id. Signal reconstruction later: `traffic_signals` nodes are preserved
  with phase programs UNKNOWN -> flagged in the gap register, never invented.
- Consequences: config validator gains optional-field checks only (existing
  914 tests must pass unmodified); new modules `extraction/audit.py` (pure)
  and `extraction/dryrun.py`; segment helper added to `stable_ids.py`
  without changing existing ID formats.

## ADR 2026-12-10 (M4): netconvert conversion path and netOffset

- Two OSM->SUMO paths now coexist. The project's own deterministic writer
  (`traffic_twin.sumo.pipeline/writer`) remains for reproducible unit
  artifacts and tests. For SUMO-executable networks the authoritative path
  is Eclipse SUMO `netconvert` 1.29.0 (`traffic_twin.sumo.netconvert`,
  `scripts/convert_sample_sumo.py`, `scripts/convert_pilot_sumo.py`).
  Rejected: extending the custom writer to mimic netconvert (duplicates
  SUMO junction/TLS logic and drifts from the engine).
- Command shape: `netconvert --osm-files <clip>.osm.xml --proj.utm
  --lefthand -o <out>.net.xml`. `--proj.utm` derives UTM zone 45N
  (`+proj=utm +zone=45`), matching EPSG:32645 in `coords.py`.
- netOffset is conversion-specific (depends on input extent) and is NEVER
  hardcoded: sample district [-331778.34, -3065299.04], full pilot
  [-327832.05, -3060432.25] (metres, comma-separated in the net). Absolute
  EPSG:32645 = stored coordinate - netOffset; verified on the sample
  centre junction to <1 cm vs pyproj. Unity origin remains TBD at M9.
- TLS handling: OSM `highway=traffic_signals` nodes become traffic_light
  junctions with generated tlLogic programs (sample: 4; full pilot: 29/29
  signal nodes). Phase timings are netconvert-generated placeholders, NOT
  field data - flagged for M-later signal reconstruction; never presented
  as real signal timings.
- netconvert splits ways at every node, so edge counts far exceed the
  simplified OSMnx graph (full pilot: 194,812 SUMO edges vs 44,639 directed
  graph edges). SUMO ids join to OSM ids via the existing idmap scheme;
  the custom-writer and netconvert outputs are NOT interchangeable.
- Sublane model for motorcycles: decision recorded under ADR (M6) below.

## ADR 2026-12-10 (M6): lane/speed policy, synthetic demand baseline, sublane

- Lane/speed policy for netconvert nets (the SUMO-executable path): OSM tags
  win where present; everywhere else netconvert's typemap defaults apply.
  Measured OSM coverage on the M2-U2 real graph: lanes 7.82%, maxspeed
  2.46% - so >90% of converted lane/speed values are typemap defaults, NOT
  observations. Every M6 manifest records this coverage plus
  `traffic_twin.sumo.demand_scenarios.audit_converted_net` distributions
  (lane counts/speeds per highway class) so the assumption load is visible.
  The project's own converter keeps its stricter
  observed/default/assumed origins (`lane_policy.LaneSpeedPolicy`); the two
  paths are not mixed in one artifact.
- Sublane decision: NOT adopted for the M6 baseline. Motorcycles use the
  standard lane-based model as a short vehicle class (length 2.1 m).
  Justification: sublane lateral behaviour would be invented (no measured
  lateral distributions), it changes netconvert/simulator cost on the
  194,812-edge pilot net, and the M6 scenarios are explicitly uncalibrated.
  Revisit only with classified-count calibration data. Recorded here
  before M6 demand generation, per the earlier action.
- Demand baseline generator (`demand_scenarios.generate_scenario`): seeded
  random connected walks (4-12 passenger-allowed edges) over the converted
  net, uniform departures in the first 70% of the window, vehicle types
  drawn from ASSUMED shares {motorcycle 0.45, passenger_car 0.25, tempo
  0.10, bus 0.10, truck 0.10} (NOT measured; calibration_required stays
  true in `configs/demand/demand.yaml`). Tempos/three-wheelers use vClass
  passenger with tempo dimensions (no SUMO three-wheeler class). Vehicle
  dimensions/speeds in `DEFAULT_VEHICLE_TYPES` are assumed modelling
  values. This is a plumbing/baseline generator, not an OD matrix and not
  assignment; scenarios remain `observed=False` at the type level.

## ADR 2026-12-10 (M8): SUMO-to-Unity protocol v1

- Full design: `protocol/README.md` (schema `protocol/frame.schema.json`,
  reference implementation `src/traffic_twin/protocol/`).
- Transport: **TCP, 4-byte little-endian length-prefixed UTF-8 JSON**,
  default bind 127.0.0.1, no third-party dependency either side (Python
  stdlib server; Unity built-in TcpClient specified for M9). Rejected:
  UDP (reliability layer), WebSocket (non-stdlib server), ZeroMQ (native
  deps), named pipes (Windows-only), gRPC/protobuf (v2 candidate),
  TraCI-direct-from-Unity (violates authority split).
- Wire coordinates are **EPSG:32645 metres** (net coord − netOffset at
  the source boundary); HELLO_ACK carries an advisory session origin
  (centroid) that clients subtract in double precision before float32
  rendering. Heading is SUMO angle; Unity mapping is the existing
  `traffic_twin.coords` identity convention (x=east, z=north, yaw =
  SUMO angle) — not re-decided here.
- Session: HELLO/HELLO_ACK version negotiation (v1 only), monotonic
  `seq` shared by frame/event/snapshot, PING/PONG, RESYNC→SNAPSHOT,
  BYE, five error codes. Flow control is TCP backpressure (no dropping;
  `dropped_since_last` reserved, always 0 in v1 reference). Security:
  localhost-only, no auth in v1 (documented; additive token path noted).
- Measured (loopback, paced 10 ms/frame): sample recording 119 frames /
  184,337 wire bytes; full-pilot recording 51 frames / 283,450 wire
  bytes; coordinate spot-checks exact. Unity client remains M9 (GATE:
  Unity not installed); Â§12 of the protocol README is its specification,
  including the deferred JSON-parser choice (Newtonsoft vs JsonUtility
  DTOs) to be recorded at M9.

## ADR 2026-12-11 (M9): live source, auth/TLS, Unity client sources, web viewer

- Live adapter: `protocol/live_source.py` converts `traci_runner` v0
  frames on the fly (no recording). Each server connection starts a fresh
  seeded SUMO run — deterministic single-client v1 behaviour, documented
  in `live_source.py`; shared-run broadcast is a v2 concern.
- Auth/TLS (additive v1.x, no wire break): optional HELLO `auth_token`
  (constant-time compare, new `unauthorized` error code) and optional TLS
  wrapping (`ProtocolServer(tls_context=...)`, client SSL contexts).
  Default remains plaintext on 127.0.0.1. Live measurement bug fixed:
  server reader no longer treats socket timeouts as EOF during SUMO
  stepping gaps.
- Unity JSON choice (deferred since M8): **Newtonsoft-for-Unity**
  (`com.unity.nuget.newtonsoft-json`), recorded in `unity/README.md`.
  C# client sources are written to the §12 spec but NOT editor-compiled
  (no Unity/.NET on dev machine; owner GATE remains).
- Web viewer: Three.js 0.160.0 vendored under `viewer/vendor/` (MIT,
  ~1.3 MB, offline-capable) replaying `scripts/export_viewer_data.py`
  output. Viewer is a recording client only; it does not use the protocol
  server and never simulates. Sample net only (full-pilot web export
  deferred).

## ADR 2026-12-11 (M10, directive v2): corpus accounting, paths, install fallback

- Precedence resolutions (§14 applied, logged here): (1) Directive §4
  counted roots do not include legacy `data/generated/` or `viewer/` —
  counted corpus starts at the new roots; legacy outputs stay valid
  pipeline evidence but are not double-counted. (2) `unity/` (M9 client)
  vs `unity/KTDT/` (v2 project): M9 sources copied into KTDT
  `Assets/KtdtRuntime` (same `TrafficTwin.*` namespaces for M10; rename to
  `Ktdt.*` deferred to M14 editor compile); legacy folder retained.
  (3) Unity Hub winget install does not materialize on this machine
  (verified: no exe after install/uninstall/reinstall) → direct official
  editor installer from the Unity archive is the fallback (§8.1 intent;
  version/changeset recorded in `docs/ENVIRONMENT.md`).
- Counting: SHA-256 dedupe across counted roots; provenance defaults per
  root in `data/provenance.json` (roots without defaults fail coverage
  until fetchers register rows — by design). Goldens under
  `tests/fixtures/` are the only small binaries committed under data-like
  paths.
- Documents-copy reconciliation: stale at M0 (`85b7462`), strictly behind
  Desktop canonical — ignored from now on (§1).
- Licence gate remains owner-only (Hub sign-in + Personal licence);
  polled by batchmode compile each milestone, never blocking other work.


## ADR 2026-12-14 (S2): Desktop/Documents reconciliation; storage goal retired

- **Supersedes** the M10 entry above that called the Documents copy stale at
  `85b7462`. Audited read-only on 2026-12-14: Documents is at `e1050df`
  (Desktop's HEAD before S1), with no unpushed commits, no stashes, no other
  branches, no untracked non-ignored files, and 3 uncommitted files.
- `docs/HANDOFF.md` exists in neither copy (PLAN A1 closed: it never existed).
- Disposition of every Documents-only change:

| Documents-only change | Disposition | Reason |
|---|---|---|
| `scripts/bake_buildings_real.py`: `_parse_height`/`_parse_levels` numeric handling (uncommitted) | Superseded by `4ae89c5` | Partial fix: still failed 28 of 71 regression cases, incl. `ValueError` on `"1.2.3m"` inside `_add_height_attributes`. Replaced by a complete fix plus `tests/test_bake_buildings_parsing.py` (HEAD failed 31/71; fix passes 71/71 in `.venv`, win32, Python 3.12.10). |
| `data/MANIFEST.sha256` (uncommitted, 30 files) | Not ported | Generated manifest of the Documents copy's own `data/` tree. Desktop's tracked manifest describes Desktop's tree (279 files). |
| `docs/STORAGE_REPORT.md` (uncommitted) | Not ported | Generated from that manifest. It reports 4 synthetic files (34,164,835 B) where Desktop's report says 0 synthetic: evidence for PLAN A4, to be resolved file-by-file in S4. |

- Desktop is canonical. The Documents copy is left untouched; it holds the only
  record of which M13R outputs were synthetic, so the owner should keep it at
  least until S4 has compared its `data/` tree.
- **Storage target retired (PLAN A10, owner directive 2026-12-14):** the
  50-60 GB / 56 GB figures in `docs/STORAGE_BUDGET.md` and the "gold band"
  check in `docs/STORAGE_REPORT.md` are historical and informational only.
  Never generate or download data to fill a budget. Byte counts and the
  real/synthetic split stay useful as provenance.
- **Stale statement (PLAN A9):** the CHECKPOINT M13R line "Unity: NOT installed
  (GATE)" is wrong; `docs/ENVIRONMENT.md` (Unity 2022.3.62f3, batchmode compile
  exit 0 at M12) is authoritative. CHECKPOINT is an append-only log and is not
  rewritten. The render pipeline (`pyproject.toml` says HDRP) is decided in S10;
  URP is proposed.
- **Environment conflict found:** see `docs/ENVIRONMENT.md`, "Known conflict:
  PROJ database (S2)". `tests/test_m13r_geodata.py` gives 9 passed, 6 failed in
  `.venv` on the owner machine (DEM, Sentinel and manifest classes). The same
  file gives 15 passed on clean Linux (Python 3.13, rasterio from PyPI). The
  failures are not caused by `4ae89c5`: none of those code paths changed.


## ADR 2026-12-15 (S3): one pinned study boundary - five-municipality valley, 117.948 km2

- **Decision (owner, 2026-12-15):** the study area is the union of five local units
  from Open Knowledge Nepal `bagmati.geojson` (sha256 `f09aff92...c20ec`, CC BY 4.0):
  KATHMANDU/Kathmandu 49.475, LALITPUR/Lalitpur 36.090, KATHMANDU/Kirtipur 14.716,
  BHAKTAPUR/Madhyapur Thimi 11.127, BHAKTAPUR/Bhaktapur 6.540 = **117.948 km2**
  (EPSG:32645), with the existing 500 m extraction buffer (159.983 km2). This supersedes
  the KMC pilot (49.475 km2) as the configured AOI. It is not the whole valley basin.
- **Pinned file:** `configs/boundaries/kathmandu_valley_5mun.geojson` (tracked, 11,696 B,
  sha256 `036a968d...401702a`), single feature `aoi_id: valley`, written deterministically by
  `scripts/create_valley_boundary.py`; `--check` re-derives it from the source and compares
  geometry (symmetric difference < 1 m2). Pinned in `configs/network/network.yaml`,
  `assets/MANIFEST.csv` (`valley_boundary_geojson`) and
  `datasets/metadata/kathmandu-valley-5mun.yaml` (read by preflight via `study_area.metadata_path`).
- **117.95 vs 133.7 km2 explained:** same polygon (symmetric difference 0.000000 km2). The old
  `create_valley_boundary.py` reported `deg2 * 111.32**2`, which ignores latitude; the ratio
  1.1337 matches 1/cos(27.68 deg). 133.7 km2 was never a real area.
- **Found:** `data/derived/valley_network/boundary.geojson` on Desktop is a byte-identical copy of
  the whole Bagmati province file (124 features, 20,297.8 km2), not a valley outline, yet it was the
  `--boundary` for the M13R DEM/Sentinel/buildings bakes in `src/ktdt/build_all.py`. `build_all.py`
  and the bakers' usage now point at the pinned file. M13R outputs baked against the province file
  are suspect; S4 re-checks them (likely cause of 233,653 vs 22,912 buildings, NOT VERIFIED).
- **Code changes:** `src/traffic_twin/valley_boundary.py` (selection by (DISTRICT, GaPa_NaPa), area
  in EPSG:32645, canonical serialisation); `extraction/dryrun.py` finds the manifest row by the
  configured `relative_path` (falls back to `bagmati_boundary_geojson`); `osm/preflight.py` reads
  dataset metadata from `study_area.metadata_path` (default: KMC pilot file). `extract_osm_pilot.py`
  still selects the same union itself (`--aoi valley`); a test asserts both give the same polygon.
- **Not changed:** the M11 network/SUMO net (already built on this union). Other MANIFEST rows with
  unquoted commas (M13R synthetic fallbacks) are left for S4.


## ADR 2026-12-15 (S4): real-only geodata rebake on the pinned boundary

- **M13R geodata are invalid and superseded.** All three M13R bakes used
  `data/derived/valley_network/boundary.geojson`, which is the whole Bagmati province
  (124 features, 20,297.8 km2; S3), not the valley. They are kept untouched under
  `data/derived/terrain_imagery_buildings/` and labelled `superseded` by
  `scripts/storage_report.py`. Defects found in the old code, in addition to the boundary:
  - DEM: merged EPSG:4326 GLO-30 tiles using EPSG:32645 metre bounds and a 30 "degree"
    resolution, then wrote the array under a UTM transform without reprojecting. On a synthetic
    tile it returned 0 valid cells of 441 sampled.
  - Sentinel-2: full-tile band downloads, float reflectance cast to uint16, scene chosen by
    scene-level cloud; the Planetary Computer fallback called `.get()` on a pystac Item.
  - Buildings: ways only (no multipolygon relations), largest clipped part only,
    `except Exception: pass`, a hard-coded PBF date 2024-11-28 (the PBF header says
    2026-11-27T21:21:21Z), and reuse of any existing parquet.
  - The ">600 s overlay timeout" follows from the size of the M13R inputs (Sentinel
    26,227 x 16,299 x 4, about 6.8 GB as float32; DEM 8,743 x 5,433). This was computed from the
    M13R manifests, NOT profiled. The new overlay takes 137-156 s end to end.
- **22,912 vs 233,653 buildings.** The new extractor keeps 233,825 buildings, of which 233,654
  come from closed ways and 171 from multipolygon relations. The brief's 233,653 has no source in
  git history or the docs; it is within one of the closed-way count, so it was probably a
  ways-only count of the same area (NOT VERIFIED). The M13R 22,912 cannot be attributed to a single
  defect above without rerunning the old code, which was not done.
- **Environment:** PostgreSQL 18/PostGIS sets `PROJ_LIB` and `GDAL_DATA` machine-wide.
  `traffic_twin.proj_env` drops them per process when they point outside the interpreter
  prefix (`9b27f08`); `tests/conftest.py` and the four geo scripts call it. The 6 Windows
  failures in `test_m13r_geodata.py` are gone.
- **Method** (outputs under `data/derived/s4_geodata/`; synthetic fallbacks only with
  `--allow-synthetic`, which no S4 run used):
  - `traffic_twin.rasters`: a grid snapped to the pinned boundary in EPSG:32645; `WarpedVRT`
    windowed resampling, so only the study window of remote COGs is read; NaN outside the
    boundary; COG output.
  - DEM: Copernicus GLO-30 tile N27 E085, a DSM (buildings and trees included, not bare earth),
    EGM2008 heights (EPSG:3855), bilinear to 30 m. The bake refuses to write if < 99 % of
    boundary cells have elevation. Licence URL and the required notice are in the manifest.
  - Sentinel-2 L2A: Earth Search STAC; the footprint must contain the AOI; the scene with the
    least SCL cloud inside the AOI wins (then the latest). B02/B03/B04/B08 + SCL at 10 m.
  - **Reflectance convention (bug found and fixed, `9d1df15`):** Earth Search `sentinel-2-l2a`
    DN for processing baseline >= 04.00 already have BOA_ADD_OFFSET removed, but the STAC
    `raster:bands` still publish offset -0.1. Applying it made 81 % of blue and 38 % of red cells
    negative. Evidence: github.com/sertit/eoreader/discussions/120 (checked against source
    granules there) plus this scene's statistics. The baker now applies scale only for that case,
    records `stac_offset`, the applied offset and the reason per band, and refuses output when
    more than 1 % of valid cells in any band are negative.
  - Buildings: `traffic_twin.buildings` (libosmium areas from closed ways and multipolygon
    relations, `building=no` excluded, every clipped part kept, every object counted with an
    accounting invariant, provenance from the PBF header, reuse only on matching hashes).
  - Co-registration: `traffic_twin.alignment` grid-searches the shift of the OSM building mask
    (+-30 m in 10 m steps) that maximises mean NDVI(2-cell ring) - mean NDVI(buildings) on
    SCL-clear cells. This replaces the M13R lattice "control points", which measured nothing.
    **Bug found and fixed (`7e143cd`):** NDVI was unbounded where red + NIR ~ 0, which produced a
    contrast of ~1,227 and a spurious 20 m offset; NDVI is now NaN for negative bands or a band
    sum < 0.02, and the overlay refuses an index outside [-1, 1].
- **Results** (Windows `.venv`, Python 3.12.10; job logs in `.ktdt_cache/joblogs/`):

  | Layer | Result | Wall time |
  |---|---|---|
  | DEM `dem_utm.tif` (sha256 `31e4d8ce...`) | 658 x 528 cells at 30 m; 131,086 of 131,086 boundary cells valid (= 117.98 km2); elevation min 1,243.7, median 1,313.6, p98 1,399.6, max 2,250.2 m (EGM2008, DSM) | 20.0 s |
  | Sentinel-2 `sentinel_utm.tif` (sha256 `4ec127a1...`) | scene S2A_45RUL_20241227_0_L2A (baseline 05.11), chosen from 12 scored of 29 covering of 34 found (2024-10-01..12-31, scene cloud < 30 %); AOI cloud 0.0, AOI no-data 0.0; 1,179,470 cells; median reflectance B02 0.081, B03 0.096, B04 0.110, B08 0.171; negative fraction 0.0 in every band | 194.3 s |
  | Buildings `buildings.parquet` (sha256 `64ed10c2...`, code `b05c011`) | 233,825 kept (233,654 ways, 171 relations, 17 multipolygons, 1,518 clipped); 8,302,410 building ways and 2,090 relations read; 7,946,328 outside the bbox, 124,303 outside the boundary, 1 geometry error, 4 closed ways not assembled; footprint 23.49 km2 (19.9 % of the valley), mean 100.4 m2, median 79.1 m2 | 1,806.5 s |
  | Heights | only 223 buildings (0.1 %) have an observed `height`; 13,148 come from `building:levels` x 3 m, 220,038 from class defaults and 416 from the global default. Building heights are estimates, not observations. | - |
  | Co-registration `alignment.json` (sha256 `4cbe383f...`) | best shift (0, 0) m; contrast 0.0575 at (0, 0) vs 0.041-0.051 at the four 10 m neighbours and 0.027-0.031 at +-30 m; OSM footprints and Sentinel-2 agree within one 10 m cell. The DEM is on the same grid but was not co-registered independently. | 156.0 s |

- **Labels (A4):** `scripts/storage_report.py` used to call every file "real". Files now carry
  observed / derived / simulated / synthetic / superseded / project / cache by a documented rule
  (`5c0738c`). Inventory on 2026-12-15: 288 files, 0.556 GB, provenance 100 %, 0 duplicates;
  derived 19, simulated 79 (M12 SUMO runs on synthetic demand), superseded 157, project 33,
  synthetic 0. The four `*_synthetic*` rows in `assets/MANIFEST.csv` point at files that are no
  longer on disk; they are marked absent and superseded.
- **Consequences for the paper:** the DEM is a surface model, so it cannot stand in for terrain
  under buildings; building heights are mostly estimated; neither feeds a traffic claim. These
  layers serve the visual demo and the network-context figures only.


## ADR 2026-12-18 (S5): SUMO network audit; keep the M11 net unchanged for now

- **Tools:** `traffic_twin.sumo.net_audit` (structure), `traffic_twin.sumo.net_smoke` (routable
  synthetic trips, teleport locations), `scripts/audit_sumo_net.py`, `scripts/compare_tls_join.py`.
  Reports: `data/derived/s5_net_audit/sumo_net_audit.json` (sha256 `2e32e3be...`) and
  `tls_join_comparison.json` (sha256 `d56a5721...`). Run on Linux, Python 3.13, SUMO 1.29.0.
- **Reproducible net:** netconvert 1.29.0 on Linux, from the same OSM XML, gives the Windows
  `valley.net.xml` exactly once the header comment and line endings are ignored.
- **A7 closed, internal elements inflate the counts:**

  | | Total in net | Internal | Real | OSMnx graph | Difference |
  |---|---|---|---|---|---|
  | Junctions / nodes | 82,210 | 50,789 | 31,421 | 31,233 | +188 |
  | Edges | 330,555 | 254,312 | 76,243 | 75,813 | +430 |

  Quote only the "Real" column. Real lane length is 4,612.8 km against 5,399.7 km in the graph
  because SUMO cuts lanes back at junctions; measured centre to centre the net is 5,506.8 km.
  Both are directed lengths.
- **Boundary:** the M11 extraction used the five-municipality union, not the province file next to
  it: 117.947795 km2 core and 159.983111 km2 buffered, both equal to the pinned polygon. Of the
  real junctions, 23,626 are inside the boundary, 7,199 in the 500 m ring and 596 beyond it.
- **Connectivity (passenger cars):** 65,419 of 76,243 edges (85.8 %) admit cars. Of those, 64,976
  (99.3 % by count, 99.0 % by length) form one strongly connected component, and 440 edges
  (39.8 km) are cut off from it both ways. SUMO's `netcheck.py` finds the same 65,419 edges and a
  largest weak component of 64,979. The connected shares for buses, trucks and motorcycles are
  within 0.1 percentage point; motorcycles can use slightly more edges (66,938).
  There are 8,063 cul-de-sac junctions, and 2 car edges with no exit.
- **Signals:** all 47 OSM signal nodes became controllers, matched by id, all inside the boundary.
  They are not 47 intersections: 14 have two legs or fewer, and at a 60 m radius the 47 nodes form
  26 groups, 23 of which contain a node with three or more legs. New Baneshwor alone has five
  separate controllers. Never report "47 signalised intersections".
- **Model defects that matter for the paper (not fixed; each is a method decision for the owner):**
  1. *Speeds.* Only 3.4 % of road length has an OSM `maxspeed`. The rest takes netconvert defaults:
     trunk, primary and secondary 100 km/h, tertiary 80, residential 50. Vehicle types are capped at
     40-50 km/h, so cars do not drive at 100, but routing and right of way still use these values.
  2. *Service roads.* The default type map admits only pedestrians, bicycles and deliveries, which
     closes all 9,263 service edges (518.6 km) to cars and motorcycles.
  3. *Turn restrictions.* The policy OSM XML has no relations, so no restriction reached the net.
  4. *Lanes.* Only 8.2 % of length has an OSM `lanes` tag.
- **Smoke run (SYNTHETIC random OD, assumed mix):** 1,000 trips, mean 8.4 km: all entered and
  finished, 0 collisions, 26 teleports. All 26 were within 80 m of the two signal nodes at
  Araniko Highway near 27.675 N 85.353 E. The M12 walks (about 0.5 km) could not show this.
- **Tested and rejected: "unjoined signals cause the teleports".** Same trips on three nets:

  | Net | Controllers | Teleports, seeds 42 / 43 / 44 |
  |---|---|---|
  | separate (M11) | 47 | 11 / 0 / 0 |
  | `--tls.join` | 29 | 9 / 0 / 5 |
  | `--tls.join --junctions.join` | 26 | 59 / 0 / 7 |

  Joining does not reduce teleports here, and three seeds are too few to rank the nets. The cause at
  Araniko Highway is open. (The counts differ from 26 because this test draws trips only from edges
  shared by all three nets.) The M11 net stays; S6 should avoid that junction or model it by hand.
- **PROJ bug fixed:** `import sumo` sets `PROJ_LIB`/`PROJ_DATA` to SUMO's database for the whole
  process, after which rasterio fails. `netconvert.sumo_home()` now finds the package without
  importing it; netconvert still receives SUMO's PROJ data. This cured 14 failures in a full Linux run.
- **Candidate corridor for S6 (owner decides; needs a field check that the signals operate):**
  Kanti Path/Tridevi Sadak (`313286659`), Narayanhiti/Hattisar (`31151322`), Hattisar/Tin Dhara
  (`31151047`) and Sama Marg (`296319783`). Each is a single controller with 3-4 legs on primary
  roads, so none needs joining.


## ADR 2026-12-18 (S5b): Kathmandu-specific SUMO network v2 and S6 corridor

The owner delegated the four decisions left open in ADR S5 ("whichever approach is most practical
in the context of Kathmandu Valley"). They live in `configs/sumo/kathmandu_net.yaml` and
`configs/experiments/s6_corridor.yaml`. All are modelling assumptions unless a source is named.

1. **Speeds.** Police set 50 km/h on major valley roads and 20 km/h on their service tracks
   (english.onlinekhabar.com/50-kmph-speed-limit-kathmandu.html; english.nepalnews.com). So:
   trunk and primary 50, secondary 40, tertiary/unclassified/residential 30, living street, service
   and track 20. The values below 50 are assumed for narrow streets. An OSM `maxspeed` still wins, but is
   capped at 50 (47 ways were tagged 60 or 80, 43 of them on Araniko Highway). These are limits, not
   measured speeds. `lane_policy.py` now uses the same table (trunk 60 -> 50), enforced by a test.
2. **Service roads** open to cars, taxis and motorcycles at 20 km/h; buses and trucks stay off.
   Opening them would have made private land a shortcut, because netconvert ignores
   `access=private`. Ways closed to general traffic (`no`, private, military, official, permit,
   service) are therefore closed explicitly: 238 ways, plus 5 that admit motorcycles only.
3. **Turn restrictions** restored from the pinned PBF: 57 touch the network, 55 are usable, 2 lack a
   member. The build fails if any banned turn is still possible. OSM certainly misses others.
4. **Corridor** `narayanhiti_north`: Keshar Mahal, Durbar Marg, Narayanhiti Path/Hattisar, Sama Marg.
   Reasons: one controller per junction, an arterial drivable in both directions with no other signal
   in between, and a published study of the first two junctions (Bajracharya and Dhungel 2023, cycles
   115 s and 116 s). Durbar Marg has no signal in OSM; it is added on that study's evidence by merging
   its 8 micro-nodes. Positions agree with the paper within 6 m. Tin Dhara (`31151047`, the S5
   candidate) is left out because it lies on a branch. **Whether these signals run today is NOT
   VERIFIED**: see `docs/corridor-field-check.md`.

- **Build:** `scripts/extract_turn_restrictions.py`, then `scripts/build_valley_net_v2.py`, into
  `data/derived/valley_sumonet_v2/`. The M11 net is kept unchanged for the record; S6 uses v2.
  The netconvert header is stripped, so equal inputs give an equal file: net sha256
  `a62b8ff3...`. Built on Linux; a Windows rebuild is NOT VERIFIED.
- **Audit v2 vs M11** (`data/derived/s5b_net_audit/sumo_net_audit.json`):

  | | M11 | v2 |
  |---|---|---|
  | Real junctions / edges | 31,421 / 76,243 | 31,414 / 76,234 |
  | Edges cars can use | 85.8 % | 96.9 % |
  | Largest strongly connected part (cars) | 99.3 % | 99.1 % |
  | Controllers | 47 | 48 |
  | Equal-priority (`right_before_left`) junctions | 1,537 | 12,558 |

  The last row follows from the lower speeds: SUMO treats slow, equal roads as uncontrolled
  junctions. This is a model rule, not an observation.
- **Same 1,000 synthetic trips on both nets** (`net_comparison.json`); all trips finished:

  | Seed | Teleports M11 | Teleports v2 |
  |---|---|---|
  | 42 | 94 | 13 |
  | 43 | 21 | 28 |
  | 44 | 92 | 28 |

  Fewer in total (207 vs 69) but not for every seed, so no claim of a significant improvement. The
  remaining ones are at Koteshwor, Satdobato and New Baneshwor; none touched the S6 corridor.
- **Still assumed:** lane counts (8.2 % tagged), all signal programs, all demand.


## ADR 2026-12-18 (S6): experiment harness on a corridor subnetwork

- **Subnetwork.** A valley run needs about 3 minutes and 2.7 GB, too much for a sweep. The corridor plus
  about 350 m on each side is cut out of v2 (`configs/experiments/s6_subnet.yaml`): 371 junctions,
  813 edges, only the 4 corridor signals. `scripts/build_s6_subnet.py` refuses the cut unless signal
  programs, controlled connections, lane speeds and permissions equal the parent, and edge lengths
  change only next to the cut. Cost: traffic cannot divert around the area.
- **Demand (SYNTHETIC).** Poisson arrivals at the main roads crossing the boundary (12 entries, 12
  exits). Exit choice is weighted by road class x lanes x an OD-pattern multiplier; all weights are
  assumed. The level is the total vehicles/hour entering. Vehicle mix: the assumed M6 mix.
- **Same traffic for every controller.** Routes are fixed free-flow shortest paths, computed once per
  (pattern, level, seed) with duarouter. SUMO's own routing at departure uses live speeds, so it would
  have given each controller different traffic. Cost: drivers never re-route around congestion.
- **Timeline.** 600 s warm-up, 1,800 s measured, 1,200 s drain with demand still running.
  `scripts/check_warmup.py` tests the warm-up: a demand is steady if, for every seed, the mean load
  (vehicles driving or waiting to enter) in the second half after the warm-up is at most 1.25 times
  that in the first half. With placeholder timings 1,000 and 1,500 vehicles/hour pass, except
  `to_centre` at 1,500 (growth up to 1.37). **Every level from 2,000 up fails in every pattern**: the
  load keeps growing, so no warm-up length helps and delay depends on the run length.
- **Metrics.** Delay = time loss + departure delay over vehicles SCHEDULED in the window, including
  those still driving or never admitted (their delay is a lower bound and they are counted). Averaging
  finished trips only would reward a controller that blocks traffic. Queue = vehicles below 0.1 m/s
  within 150 m upstream of a signal. Also throughput, teleports and collisions in the window.
- **Reproducibility.** A run is reused only if network, config, seed, harness code and SUMO version are
  unchanged.
  Forcing all 45 pilot runs again gave a byte-identical `runs.csv`.
- **Superseded numbers:** the pilot and warm-up figures below were measured before S7 corrected the lane
  use at Durbar Marg and Narayanhiti. ADR S7 has the current ones.
- **Pilot** (`data/sim_out/s6_pilot/`, 3 patterns x 5 levels x 3 seeds, placeholder timings; 45 of 45
  runs completed, no collisions). Mean delay in seconds over 3 seeds:

  | Vehicles/hour | balanced | north_south | to_centre |
  |---|---|---|---|
  | 1,000 | 60 | 56 | 61 |
  | 1,500 | 72 | 69 | 92 |
  | 2,000 | 189 | 182 | 319 |
  | 2,500 | 498 | 559 | 715 |
  | 3,000 | 761 | 770 | 1,046 |

  Throughput levels off near 2,000-2,200 vehicles/hour (1,850 for `to_centre`), so saturation begins
  between 1,500 and 2,000 (see the warm-up check). From 2,500 up, some vehicles are never admitted and teleports appear (up to
  15 per run): controller rankings there need care. These numbers describe placeholder timings and
  assumed demand. They are not an estimate of Kathmandu delay or capacity.
- **For S8:** report steady and oversaturated demand separately. Oversaturated delay is comparable
  between controllers only at the same run length, and must not be read as a stable average. Repeat the
  warm-up check per controller, because a better controller raises capacity.
- **For S7:** register controllers in `traffic_twin.experiments.controllers`; no runner change needed.


## ADR 2026-12-18 (S7): baseline controllers; corrected lane use at two junctions

- **Network defect found and fixed.** netconvert had let some lanes serve U-turns only: 3 of the 4 lanes
  from Durbar Marg, and one of two lanes from the west at Durbar Marg and from the east at Narayanhiti.
  `configs/sumo/kathmandu_net.yaml` (`lane_use`) now declares those approaches, and the build fails if
  any other connection in the valley changes. Only the Durbar Marg signal program changed. New net
  sha256 `053f1dd9...` (was `a62b8ff3...`), subnetwork `4a08722f...`. The lane use is ASSUMED: check it
  on site. The v2 audit was rerun; its figures did not change. The M11-vs-v2 trip comparison in ADR
  S5b was made on the earlier v2 net and was not repeated. Other junctions in the valley may have the
  same defect: not checked.
- **Pilot repeated** on the corrected net with placeholder timings: mean delay 48-51 s at 1,000
  vehicles/hour, 60-85 at 1,500, 190-437 at 2,000. The load still grows from 2,000 up in every pattern.
  `to_centre` also fails the check at 1,000 and 1,500, through one seed each (1.255 and 1.478).
- **Common rules** (`traffic_twin.experiments.signals`). All baselines use the green phases of the network
  program, 3 s yellow, 2 s all-red, 6 s minimum and (actuated) 60 s maximum green; all ASSUMED. A
  monitor checks the lights SUMO showed, independently of the controller: 0 violations in the 276 runs
  of the baselines. The placeholder has no all-red at most junctions, so it is a reference, not a baseline.
- **Controllers** (`traffic_twin.experiments.controllers`):
  - *Fixed-time:* 115 s and 116 s cycles at Keshar Mahal and Durbar Marg (published), 90 s elsewhere;
    splits in proportion to the placeholder greens, since published splits do not exist.
  - *Webster:* checked against two published worked examples (67.4 s and 80 s). Designed from the EXPECTED
    flows of the demand being run, estimated from a separate sample, so it knows the average demand but
    not the seed's arrivals. Saturation flow 1,800 vehicles/hour/lane, yielding turns 50 %: ASSUMED.
  - *Actuated:* SUMO's built-in logic with its default gaps.
  - *Max-pressure* (Varaiya 2013), acyclic, deciding every 5 s, with perfect detection of vehicles and
    their next turn within 150 m. That information does not exist in Kathmandu today.
- **Results** (`data/sim_out/s7_baselines/`, 3 patterns x 5 levels x 3 seeds x 5 controllers = 225 runs).
  Mean delay in seconds, averaged over patterns and seeds:

  | Vehicles/hour | placeholder | fixed-time | Webster | actuated | max-pressure |
  |---|---|---|---|---|---|
  | 1,000 | 50 | 65 | 45 | 41 | 25 |
  | 1,500 | 72 | 90 | 60 | 47 | 32 |
  | 2,000 | 326 | 322 | 79 | 54 | 48 |
  | 2,500 | 641 | 653 | 182 | 84 | 163 |
  | 3,000 | 907 | 859 | 378 | 295 | 457 |

  Lowest delay by case (pattern x seed, baselines only): max-pressure 26 of 27 up to 2,000
  vehicles/hour; actuated 14, Webster 3 and max-pressure 1 of 18 at 2,500 and 3,000.
- **Sensitivity** (`configs/experiments/s7_mp_sensitivity.yaml`, 96 runs, 2 patterns). Below saturation
  max-pressure beats actuated with every setting tried. At 2,500 the order depends on its tuning: deciding
  every 20 s instead of 5 s gives 72 and 105 s, against 70 and 110 s for actuated.
- **What may be claimed now:** nothing statistical (3 seeds). The working hypothesis for S8 is that the
  ranking changes near saturation AND that this change is sensitive to controller settings. S8 must
  fix the tuning rule before running, on seeds it does not report, for every controller alike.
- **Limits:** synthetic demand, assumed lane use and saturation flow, lane-based motorcycles, no
  coordination (offsets) in any baseline, no pedestrian phases.

## S8 — Paired corridor study (2026-12-19)

The owner chose equal tuning budgets, separate seeds and a coordinated fixed-time
baseline. We chose a westbound progression at an assumed 10 m/s and one global
setting per family. The [protocol](../research/methodology/s8.md) at bbb5c50
precedes evaluation. Commit d979ceb freezes the selection, including the
20 s max-pressure interval and matching 70 s fixed cycles. Retain every paired
run, report load growth and teleports, and treat inference as conditional on
this tuning sample and simulation horizon. See the [results](../research/results/s8/).

## ADR 2026-12-22 (R0): test S8 for retuning and uncertain demand

- **Why.** Four of the five S8 settings lie on the edge of their tuned range, and actuated
  maximum green was never tuned. S8 is also a set of scenarios, so it cannot say how likely
  a ranking change is. The published S8 and S9 results stay as reported.
- **Decision.** Two preregistered studies, R1 (retuning) and R2 (demand draws), in
  [robustness.md](../research/methodology/robustness.md). The owner approved both designs.
- **Harness.** `traffic_twin.experiments` stays unchanged. The hash to pin is the S9 one
  (`a35ee00f...`). It already differs from the S8 manifest (`ca2e34ad...`) because S9 enabled
  warning logs. The current harness reproduced 20 of 20 S8 runs exactly.
- **Choices made while writing the design:**
  - Per-cell settings are confirmed at 1,500, 2,500 and 3,000 veh/h only, since the other two
    levels are not developed.
  - The shortest common cycle is 44 s, set by the two four-stage junctions.
  - The informed Webster arm needs its own flow function, because the frozen one cannot take
    a class mix.
  - The primary choice set counts Webster once, as nominal. Six arms would let a planner
    hold two versions of it.
  - "Robust" uses a Wilson lower bound, since a bootstrap interval collapses when one arm
    wins every draw.
  - Latin hypercube draws with NumPy only. SciPy is not a project dependency.
- **Fallback study.** The [diagnosis](../research/results/movement/diagnosis/) found no
  setting that explains the fallback's replication result. No controller was changed.

## ADR 2026-12-22 (R1): retuned settings, accepted range edges

- Fixed 170 s and actuated 180 s stayed on the range edge after two extensions. The stop rule
  asks for the owner, who had delegated the choice. Both were kept without more tuning, and the
  amendment was public (3016644) before any confirmation run. Longer values were later
  worse on the development seeds, so neither family looks under-tuned.
- R1 runs used libsumo in process, after matching 75 published S8 runs in every compared field.
- R2 uses the retuned-global settings, as preregistered.

## ADR 2026-12-24: Unity computes vehicle physics on top of SUMO

- **Decision (owner).** Unity stops being a read-only client in the interactive simulation. It computes how vehicles near the
  viewer move. This replaces the M8 authority rule for that mode only.
- **Split.** SUMO supplies the network, demand, routes and signal states, and moves every vehicle far from the viewer. Unity takes over a
  vehicle inside a set radius, moves it with its physics engine, and returns position, heading and speed each step.
  SUMO places the vehicle there (`vehicle.moveToXY`), so the rest of its traffic reacts.
- **Research stays separate.** Every experiment, table and claim uses SUMO alone, without Unity. Output of the
  interactive mode is not evidence and must not enter `research/results/`.
- **The paper case stays exact.** It always draws SUMO's own positions. In the regional demonstration Tab switches physics on or off.
- **Risks.** Physics results depend on frame rate and hardware, so a run cannot be repeated exactly. A fixed physics step
  reduces this and does not remove it. Handovers can lose or duplicate vehicles, which U4 must test.
- **Status 2026-12-25.** Unity moves vehicles within 180 m of the camera along SUMO's recorded routes. Nothing is sent back to
  SUMO yet, so the rest of the traffic does not react to them.

## ADR 2026-12-25: Unity runs on the website

- **Decision (owner).** The website shows the Unity simulation itself, not only the 2D map.
- **Second project.** Only Unity 6000.7.0f1 has the Web module here, and opening the desktop project in it would convert it. So `unity/KTDT-Web`
  tracks only its own sources, and `scripts/make_web_project.py` copies the shared ones and rewrites four physics names.
- **Streaming.** The baked valley is 533 MB. The website holds a base pack and 224 blocks for the five municipalities plus 500 m, 96 MB in all.
  Streets, buildings and objects are byte-identical to the desktop files (tested). Terrain heights, channels, land cover and the satellite image are reduced.
- **Traffic.** The page uses the live browser model, because SUMO cannot run there. It is labelled as simulated and is not evidence.
- **Limits.** The visitor's car affects the traffic behind it in its lane only. Pedestrians and crossing traffic ignore it.
