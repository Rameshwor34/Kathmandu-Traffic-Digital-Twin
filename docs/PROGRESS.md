# Project progress and next milestones

Updated: 2026-12-03

## Current verified state

- The project is on `main` at `7cc06004f85c4e785296a4880598f615bc6b2926`
  (`feat(osm): add safe complete-geometry pilot extraction`), following
  `d15038d` (`feat(config): validate Kathmandu mixed motor-vehicle policy`)
  and `4722253` (`feat(network): add deterministic Kathmandu road access
  policy`).
- Windows Python 3.12.10 is available in `.venv`. OSMnx 2.2.0, NetworkX 3.7,
  GeoPandas 1.2.0, Shapely 2.2.0, PyProj 3.8.0, PyOsmium 4.3.2, and Pyogrio
  0.13.0 are in the project environment. Pyogrio reports GDAL 3.12.4 and
  driver enumeration succeeds; a real vector export has not been validated.
- The municipal boundary is checksum-pinned (`bagmati.geojson`, SHA-256
  `f09aff...c20ec`) and measures 49.475 km² in EPSG:32645 (OSM relation
  `12394677`). It is a Kathmandu Metropolitan City graph-QA pilot, not a
  Kathmandu Valley boundary.
- Existing local graph artifacts and prior audit counts come from earlier
  configurations and audits:
  - Original `drive` graph: 15,090 nodes, 38,158 directed edges, 23 signal
    nodes.
  - Policy-validation graph: 13,026 nodes, 31,451 directed edges, 20 graph
    signal nodes; its policy XML contains 29 signal nodes.
  - Control-node-validation graph: 13,035 nodes, 31,461 directed edges, 29
    signal nodes.
  - Prior road-policy audit: 10,589 source highway ways, 8,282 included ways,
    2,307 excluded ways.
  These figures are historical artifacts/audits, not interchangeable, and not
  evidence that the current complete-geometry pipeline has been run on the
  real Nepal PBF. No existing graph is designated authoritative.
- The previous implementation session reported **9 focused tests passed** and
  **168 full-suite tests passed** (using synthetic inputs and mocks) with
  `git diff --check` clean. These are reported historical results and have not
  been re-run during this documentation review. To reproduce independently,
  use a fresh project-local pytest temp directory:

  ```powershell
  $testTemp = Join-Path (Get-Location) ('.pytest-tmp-' + [guid]::NewGuid().ToString())
  if (Test-Path $testTemp) { throw "Refusing to reuse an existing test directory" }
  $env:PYTHONDONTWRITEBYTECODE = '1'
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testTemp
  ```

- The following remain unimplemented or not yet completed: real Nepal PBF
  scan/extraction with the current pipeline, an authoritative/empirically
  validated Kathmandu road graph, calibrated traffic demand, validated
  traffic-flow ground truth, SUMO conversion/simulation/calibration,
  computer-vision vehicle detection integrated into the twin, RL traffic
  signal control, and live sensor/traffic-feed integration.

## Implemented pipeline and current limits

### Chronological implementation milestones

1. **Commit `d15038d` — Configuration validation (`configs/network/network.yaml`, `src/traffic_twin/config/__init__.py`, `tests/test_config/test_loading.py`):**
   - Validates `road_selection_policy: kathmandu_mixed_motor_vehicle_v1`,
     `network_type: motor_vehicle`, `simplify: true`, `retain_all: true`,
     `truncate_by_edge: true`, and required non-empty, duplicate-free
     `preserve_access_tags` (`access`, `vehicle`, `motor_vehicle`, `motorcar`,
     `motorcycle`, `moped`, `bus`, `psv`, `hgv`, `goods`,
     `motor_vehicle:conditional`, `vehicle:conditional`, `access:conditional`).
2. **Commit `4722253` — Deterministic road-access policy (`src/traffic_twin/network/road_policy.py`, `tests/test_network/test_road_policy.py`):**
   - Implements `evaluate_road_tags` under `POLICY_ID = "kathmandu_mixed_motor_vehicle_v1"`.
   - Separates general physical road-graph membership (`CORE_ROAD_CLASSES`,
     excluding `NON_MOTOR_CLASSES` and `area=yes` features) from
     `effective_access_status`, `routing_access_status`, `routing_scope`,
     `vehicle_specific_access`, and verbatim `conditional_access` tags (never
     evaluating conditional expressions).
3. **Commit `7cc0600` — Safe complete-geometry OSM pilot extraction (`scripts/extract_osm_pilot.py`, `tests/test_config/test_osm_pilot.py`, `test_osm_policy_extraction.py`, `test_osm_policy_flow.py`, `test_osm_graphml_validation.py`):**
   - **Complete node-reference indexing:** `NodeIndexHandler` indexes all valid
     source-node locations across the entire PBF (using PyOsmium
     `sparse_file_array` in the CLI `--worker` subprocess, or
     `sparse_mem_array` for direct in-memory callers) instead of relying on a
     bounded municipal buffer.
   - **Conservative complete-geometry validation:** `_inspect_way_geometry`
     and `_assert_complete_way_geometry` require every candidate `highway` way
     to resolve all node references with valid finite coordinates before
     geometry construction. Partial geometry is never used to conclude a way is
     outside the study area. Missing node references, invalid coordinates, or
     invalid geometries abort extraction with `PilotExtractionError` and
     diagnostics (`incomplete_way_details`, `invalid_geometry_way_ids`, and
     reference counts).
   - **Policy filtering & GraphML validation:** Produces source and
     policy-filtered OSM XML, preserves `traffic_signals` node tags, loads
     the OSMnx graph, exports GraphML, and validates via
     `_validate_graphml_roundtrip` (node/edge IDs, directed multigraph keys,
     signal tags, `POLICY_GRAPH_TAGS` / access tags, geometry, lanes, and
     speed tags).
   - **Transactional staged publication & provenance:** Writes outputs to a
     sibling staging directory, hashes the source PBF before and after
     extraction, records boundary/config/script/artifact SHA-256 hashes and
     optional Git/runtime provenance in `metadata.json`, verifies the
     completion manifest in staging, publishes via same-volume rename to a
     non-existent `--output-dir`, and re-verifies the manifest at the
     destination.
   - **Worker lifecycle & ownership-guarded cleanup:** The CLI runs
     `--worker` with `MAX_EXTRACTION_SECONDS = 900`, confirms worker
     termination via `_terminate_worker_and_wait` (`process.kill()` +
     `process.communicate()`) before cleaning up index scratch and staging
     directories guarded by `.traffic-twin-run-id` (`RUN_MARKER_NAME`).
     Cleanup failures after verified publication do not invalidate the
     completed output.

### Current limits

- All Commit 1–3 tests use synthetic inputs and mocks; the complete-geometry
  extractor has not been executed against the pinned `nepal-latest.osm.pbf`
  snapshot.
- A success manifest guarantees GraphML round-trip validation passed and the
  recorded input/artifact SHA-256 hashes matched during publication checks. It
  is not a power-loss durability guarantee and does not imply SUMO readiness
  or empirical completeness.
- The source PBF is read in place and hashed before and after extraction; this
  detects ordinary changes across a run, not a transient change restored
  between those checks.
- Run-marker ownership checks mitigate accidental cross-run cleanup, but
  directory or marker replacement between ownership validation and recursive
  deletion remains a bounded TOCTOU race rather than an eliminated race.
- GraphML reload validation does not establish SUMO network-conversion
  compatibility.

## Prioritized backlog

1. **Run one controlled real-data extraction only after authorization.** Use
   a new `--output-dir`, record its manifest, and inspect input-geometry
   diagnostics, signal ID preservation, and GraphML validation outcomes.
   Preserve all existing graph artifacts.
2. **Locate the official KVDA/RSLUP vector geometry.** Kathmandu Metropolitan
   City is only the first graph-QA pilot. Keep Valley-wide claims blocked until
   an appropriate boundary is validated. Sources and scope tradeoffs are in
   [study-area-review.md](study-area-review.md).
3. **Assess SUMO conversion only after selecting and validating an
   authoritative graph.** Lane, speed, junction, signal, and endpoint
   assumptions must be explicit and tested; GraphML reload alone is not
   evidence of SUMO readiness.
4. **Add a seeded synthetic baseline only after conversion.** Mark assumptions
   and avoid claims about observed Kathmandu performance.
5. **Verify traffic-video sources before perception work.** Vehicles Nepal
   image crops are not valid traffic-demand ground truth; the preferred future
   direction for video-based vehicle analysis is suitable Kaggle traffic video
   data, subject to upstream availability, licensing, and privacy review.
6. **Only then consider forecasting/control.** Use suitable measured data or
   explicitly synthetic simulation data, compare naive baselines, and keep
   any signal control simulation-only.

## Known limits

- No validated full Valley boundary is available in this repository.
- Existing graph artifacts and prior policy-audit counts come from earlier
  configurations and must not be combined or presented as a current
  authoritative graph or real-PBF result of the Commit 3 pipeline.
- All Commit 1–3 tests use synthetic inputs and mocks; no real Nepal PBF
  extraction has been performed with the complete-geometry pipeline.
- SUMO conversion/simulation, calibrated traffic demand, validated
  traffic-flow ground truth, CV vehicle detection, RL signal control, and
  live sensor/traffic-feed integration remain unimplemented.
