# Project progress and next milestones

Updated: 2026-12-05

## Current verified state

- Phase 1.3 (OSM preflight and road-graph QA) is committed on `main` as four
  reviewable commits on top of `c2ccfcc` (`docs: record safe OSM pilot
  extraction and evidence limits`), which follows `7cc0600`, `d15038d`
  (`feat(config): validate Kathmandu mixed motor-vehicle policy`) and `4722253`
  (`feat(network): add deterministic Kathmandu road access policy`). Run
  `git log` for the exact hashes.
- Windows Python 3.12.10 is available in `.venv`. OSMnx 2.2.0, NetworkX 3.7,
  GeoPandas 1.2.0, Shapely 2.2.0, PyProj 3.8.0, PyOsmium 4.3.2, and Pyogrio
  0.13.0 are in the project environment. Pyogrio reports GDAL 3.12.4 and
  driver enumeration succeeds; a real vector export has not been validated.
- The municipal boundary is checksum-pinned (`bagmati.geojson`, SHA-256
  `f09aff...c20ec`) and measures 49.475 km² in EPSG:32645 (OSM relation
  `12394677`). It is a Kathmandu Metropolitan City graph-QA pilot, not a
  Kathmandu Valley boundary.
- The new metadata-only readiness command was run against the pinned PBF and
  boundary. It verified the PBF size (415,262,907 bytes), MD5
  `4f0ff4792fa5af080d25efc65c215ab2`, SHA-256
  `0e55f240fc4efb092639398af56930a077b4134d30e48967fc4376f8b3835fa1`,
  boundary SHA-256
  `f09aff92d41f0f0038136c30750722b054621a79e5519235699ee5add57c20ec`,
  boundary CRS, municipal feature, and measured area (49.474625 km² in
  EPSG:32645). Preflight returned `WARNING` only because available free space
  was measured but the total extraction footprint cannot be estimated
  without scanning PBF contents. No OSM records were parsed, no node/way
  counts were obtained, and the proposed output directory was not created.
- The preflight report records extraction and graph QA as `NOT_RUN`; no
  current extraction or graph QA was performed. The generated JSON/Markdown
  evidence is in the external temporary directory used for validation, not in
  the repository.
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
- Current verification after the preflight/QA changes: **51 focused tests
  passed** (`tests/test_config/test_osm_preflight.py`,
  `tests/test_network/test_road_graph_qa.py`) and **219 full-suite tests
  passed** (exit code 0, no skips, about 6-12 s). Tests use synthetic inputs
  and do not run the real PBF extraction. To reproduce, use a new temporary
  directory outside the repository:

  ```powershell
  $testTemp = Join-Path $env:TEMP ('kttd-pytest-' + [guid]::NewGuid().ToString())
  if (Test-Path $testTemp) { throw "Refusing to reuse an existing test directory" }
  $env:PYTHONDONTWRITEBYTECODE = '1'
  .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $testTemp
  ```

- The following remain unimplemented or not yet completed: parsing/extracting
  the real Nepal PBF with the current pipeline, QA of a graph produced by that
  extraction, an authoritative/empirically validated Kathmandu road graph,
  calibrated traffic demand, validated traffic-flow ground truth, SUMO
  conversion/simulation/calibration, computer-vision vehicle detection
  integrated into the twin, RL traffic signal control, and live
  sensor/traffic-feed integration.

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

4. **Phase 1.3 — OSM preflight and road-graph QA
   (`src/traffic_twin/osm/`, `src/traffic_twin/network/qa.py`,
   `scripts/osm_preflight.py`):**
   - Adds metadata/checksum/configuration/destination/disk preflight and
     unique, non-overwriting JSON/Markdown readiness reports. PBF checksums
     are streamed; PBF contents are never parsed.
   - Adds reusable graph-integrity, boundary/spatial, connectivity, OSM
     attribute-completeness, and policy-annotation QA. Boundary-crossing
     edges are separated from fully outside edges; multigraph parallel edges
     remain valid; missing geometries are reported and only receive a
     non-mutating endpoint chord for spatial comparison.
   - Adds optional QA for an explicitly selected GraphML file, hashing it
     before and after loading. No extraction worker is called. The report's
     top-level validation remains `NOT_RUN` because extraction was not run.
   - Validates required configuration fields and both configured CRS values,
     and distinguishes an unconfigured checksum pin from a mismatch and from a
     hashing failure. Reports carry an `operations` block
     (`preflight_executed`, `pbf_hashed`, `pbf_parsed`, `extraction_executed`,
     `graph_qa_executed`) so hashing is never mistaken for parsing.
   - Reports are published atomically (staged then renamed) and never
     overwrite an existing report. CLI exit codes are `0` (ready/warning),
     `2` (preflight failure) and `3` (supplied graph failed QA).

### Operations not performed in Phase 1.3

- The pinned Nepal PBF was read only to stream its MD5/SHA-256 checksums.
  No OSM record, node count, way count, or relation count was parsed.
- No extraction, no SUMO conversion, no traffic measurement, and no graph QA
  of a current extraction were performed.
- `datasets/processed/kathmandu-pilot-output*` was not created; the proposed
  destination was only safety-checked.
- Generated readiness reports were written to a temporary directory outside
  the repository and are not tracked.

### Current limits

- All extraction and graph-QA regressions use synthetic inputs and mocks; the
  complete-geometry extractor and reusable graph QA have not been run against
  a current graph generated from the pinned `nepal-latest.osm.pbf` snapshot.
- Readiness preflight has read the PBF only to hash it. It has not parsed or
  scanned PBF records, and no actual PBF node count, way count, or empirical
  index-storage estimate is available.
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

1. **Run one controlled real-data extraction only after explicit
   authorization.** Use a new `--output-dir`, record its manifest, and inspect
   input-geometry diagnostics, signal ID preservation, GraphML validation, and
   then graph QA outcomes. Preserve all existing graph artifacts. The pinned
   PBF is 415,262,907 bytes; expected scratch/index and output storage, worker
   count, timeout strategy, and recovery plan must be reviewed before the run.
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

## Stage 1 (Phase 2) — reproducible extraction pipeline

Status: implementation and synthetic validation complete; real-PBF extraction
still awaits explicit authorization.

Implemented in `src/traffic_twin/extraction/`: a versioned manifest contract,
source provenance with distinct verified/unpinned/mismatch outcomes, municipal
boundary and CRS validation with opt-in recorded repair, extraction policy
validation that refuses to infer missing values, node-index ownership and
worker-safe scratch directories, conservative complete way geometry, access
annotations with preserved (never evaluated) conditional expressions, attribute
preservation coverage, graph invariants, atomic publication, GraphML round-trip
integrity checks, and an auditable diagnostics report.

The launcher `scripts/extract_osm_pilot.py` now delegates to those modules, so
each rule has one implementation. Existing behaviour and error messages are
preserved; the full suite passes.

Still not performed: the real PBF extraction, and therefore any claim about the
current Kathmandu graph's size, connectivity or signal inventory. The 415 MB
source, ~35.5 GB of free disk space and the unknown index scratch footprint were
reported earlier; extraction remains gated on explicit authorization.

## Stage 2 (Phase 3) — advanced road-network analytics

Status: implementation and synthetic validation complete; not run against a real
extracted graph, because the real-PBF extraction remains unauthorized.

Implemented in `src/traffic_twin/analysis/`: typed metric contracts that forbid an
unavailable value from carrying a number and an estimate from being reported as
exact; weak and strong connectivity; intersection-candidate topology; road classes
with projected metric lengths; declared vs graph directionality; articulation
points and bridges on a documented projection; exact-or-sampled betweenness and a
SciPy-free PageRank; spatial extent and boundary containment; traffic-control
inventory with an explicit "completeness unknown"; access metadata without a binary
verdict; deterministic JSON/Markdown reporting that refuses to overwrite; and a
`network_analytics.py` CLI.

Documentation is in `docs/network-analytics.md`.

Still not performed: any measurement of the actual Kathmandu graph. Nothing here is
a traffic count, travel time, capacity or congestion estimate.

## Stage 3 (Phase 4) — SUMO conversion and simulation foundation

Status: conversion pipeline, structural validation, synthetic demand, configuration
and the guarded runner are implemented and tested. **No simulation has been run.**

SUMO is not installed on this machine: `sumo`, `netconvert`, `duarouter` and
`sumolib` are absent and `SUMO_HOME` is unset. Installing it needs explicit
approval, so Stage 3 labels runtime simulation `NOT_RUN` and claims nothing about
simulated traffic.

Implemented in `src/traffic_twin/sumo/`: an environment probe that resolves each
tool and parses its own version without installing anything; typed conversion
structures that refuse contradictory objects and keep source OSM ids; deterministic
junction mapping with an explicit metric projection and a no-guess rule for missing
coordinates; one SUMO edge per directed graph edge, preserving parallel ways and
direction; a lane/speed policy that records `observed`, `default` or `assumed` for
every value; topology-derived connections that state the unsupported turn-restriction
limitation; signal mapping limited to location and junction, with any program
required to be labelled synthetic and length-checked; deterministic atomic XML
serialization; XML-structural validation that says it is not SUMO validation;
synthetic demand that cannot claim to be observed; a fingerprinted simulation
configuration; and a runner that executes only when SUMO is actually present and
returns `NOT_RUN` with a reason otherwise.

Documentation is in `docs/sumo-conversion.md`.

Still not performed: SUMO installation, `netconvert`/`sumo` validation of any
generated network, any simulation, any conversion of a real Kathmandu graph, and
any calibrated demand or observed signal timing.
