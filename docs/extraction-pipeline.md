# Reproducible OSM extraction pipeline

This document describes the Stage 1 (Phase 2) extraction pipeline: its
architecture, its reproducibility contract, and the guarantees each stage
provides. It describes implemented behaviour only. Nothing here asserts that a
full `nepal-latest.osm.pbf` extraction has been executed.

## Scope and honesty rules

- The study area is **Kathmandu Metropolitan City**, not the whole Kathmandu
  Valley. The municipal boundary is approximately 49.475 km².
- The pipeline produces an **OSM-derived road graph**. That graph is a network
  representation, not a traffic simulation, and it carries no traffic counts.
- No number in a report is presented as a traffic observation. Every reported
  value carries an `origin` of `measured`, `declared`, `inferred`, or
  `not_available` (see the manifest contract below).
- Synthetic fixtures are used throughout the test suite. They are labelled as
  synthetic and are never presented as Kathmandu measurements.

## Package layout

The extraction logic lives in `src/traffic_twin/extraction/`, one module per
pipeline concern. The launcher in `scripts/extract_osm_pilot.py` is a thin
orchestrator that delegates to these modules and keeps the historical helper
names so existing callers and tests continue to work.

| Module | Responsibility |
| --- | --- |
| `manifest.py` | Versioned, strictly validated extraction manifest |
| `provenance.py` | Source file identity, checksum pins, immutability guards |
| `boundary.py` | Municipal boundary selection, CRS handling, metric area |
| `policy.py` | Extraction configuration and road-selection policy validation |
| `nodeindex.py` | Node-location index construction and worker lifecycle |
| `geometry.py` | Complete way-geometry assembly and boundary membership |
| `access.py` | Motor-vehicle access filtering and annotation |
| `attributes.py` | Road and traffic-control attribute preservation |
| `graph.py` | Graph construction invariants |
| `publication.py` | Atomic output publication and run ownership |
| `graphml.py` | GraphML round-trip integrity validation |
| `report.py` | Auditable extraction diagnostics |

## Reproducibility contract

A run is reproducible when all six of the following are recorded and pinned.

1. **Source PBF identity** — byte size, MD5 and SHA-256. The MD5 pin exists
   because the Geofabrik snapshot publishes MD5; SHA-256 is the durable
   identity used by later stages.
2. **Boundary identity** — byte size and SHA-256 of the boundary GeoJSON, plus
   the declared feature filter and source URL.
3. **Configuration identity** — SHA-256 of `configs/network/network.yaml` and
   the declared `road_selection_policy` identifier.
4. **Extraction policy** — network type, simplification, retention,
   truncation, custom filter, and the complete access-tag preservation list,
   recorded verbatim.
5. **Software versions** — Python, platform, and the versions of the geospatial
   distributions the run actually imported.
6. **Output identity** — project-relative path, byte size, and SHA-256 for
   every derived artifact.

Hashing a file proves its identity. It does **not** prove that the file was
parsed, that it contains any OSM elements, or that an extraction succeeded.
Those are separate `measured` facts recorded later in the run.

## Manifest contract

`ExtractionManifest` is the authoritative machine-readable record of a run.

### Shape

```json
{
  "schema_version": 1,
  "run_id": "8f14e45fceea167a5a36dedd4bea2543",
  "created_utc": "2026-12-05T10:00:00.000000Z",
  "generator": {"tool": "traffic_twin.extraction", "version": "1", "python": "3.12.10"},
  "git": {"revision": "2515495", "working_tree_dirty": false},
  "study_area": {
    "name": "Kathmandu Metropolitan City",
    "osm_relation_id": 12394677,
    "crs_geographic": "EPSG:4326",
    "crs_projected": "EPSG:32645",
    "area_km2": {"value": 49.474625, "origin": "measured", "unit": "km2"}
  },
  "sources": {
    "pbf": {"role": "pbf", "name": "...", "size_bytes": 0, "sha256": "...", "checksum_status": "verified"},
    "boundary": {"role": "boundary", "name": "...", "size_bytes": 0, "sha256": "..."}
  },
  "config": {"path": "configs/network/network.yaml", "sha256": "...", "policy_id": "..."},
  "policy": {"policy_id": "...", "network_type": "motor_vehicle", "simplify": true},
  "parameters": {"max_extraction_seconds": 900},
  "outputs": [],
  "graph": null,
  "metrics": {},
  "publication": {"status": "staged"}
}
```

### Rules

- `schema_version` is pinned at `1`. A reader refuses any other version rather
  than guessing at a newer layout.
- Unknown keys are rejected at every level. A silent schema change is a defect,
  so adding a field requires a version decision.
- `sources` always contains exactly the roles `pbf` and `boundary`, and each
  entry's declared `role` must match its key.
- Source `sha256` values are lowercase 64-character hex. A zero-byte source is
  rejected: it cannot be a valid PBF or GeoJSON.
- Output paths are project-relative POSIX paths. Absolute paths in POSIX
  (`/x`) and Windows (`C:\x`, `\\server\share`) spelling are both rejected on
  every platform, because the manifest must mean the same thing everywhere. The
  same rule applies to staging paths, which additionally may not contain `..`.
- `PublicationRecord(status="published")` requires a `completed_utc` timestamp
  and recorded graph dimensions. A manifest cannot claim publication without
  the measured shape of what was published.
- `ExportManifest.fingerprint()` is a SHA-256 over the canonical payload with
  the volatile `created_utc` and `completed_utc` fields removed, so two
  identical runs produce the same fingerprint.

### Metric origins

Every reported value is a `MetricValue` carrying an `origin`:

| Origin | Meaning |
| --- | --- |
| `measured` | Observed by the run itself |
| `declared` | Taken from configuration, not observed |
| `inferred` | Derived by an explicit, documented assumption |
| `not_available` | Unknown; carries no value |

`not_available` must not carry a value. Reporting a number for an unmeasured
quantity is how fabricated results enter a dataset, so the contract forbids it.

### Serialization guarantees

- JSON is written with sorted keys and a trailing newline, so byte-identical
  content produces byte-identical files.
- Writes are atomic: content goes to a sibling temporary file, is flushed and
  `fsync`ed, and then replaces the destination with `os.replace`. A crash
  leaves either the previous manifest or the new one, never a truncated file.

## Stage guarantees

Each stage refuses to continue when its own guarantee cannot be established, so a
defect surfaces where it happened rather than in a later, unrelated result.

| Stage | Guarantee | Failure it prevents |
| --- | --- | --- |
| Source provenance | Identity measured and pins checked | Processing a corrupted or substituted download |
| Boundary | One feature, valid areal geometry, projected metric area | Silently relocating or resizing the study area |
| Configuration | Declared policy and access tags complete | Making access decisions on missing evidence |
| Node index | Run-owned scratch directory, no store reuse | Mixing two runs in one index; deleting a foreign directory |
| Way geometry | Incomplete geometry is unknown, never "outside" | Silently deleting real roads |
| Access filtering | Restrictions preserved, never evaluated | Inventing a legal access verdict from tags |
| Attributes | Presence and absence both counted | Treating "0 found" as "0 exist" |
| Graph invariants | Directed multigraph with consistent coordinates | Losing one-way semantics or merging distinct ways |
| Publication | Single rename from an owned staging directory | Destroying a previous valid output |
| GraphML | Reload preserves every required semantic | Publishing a graph that lost tags or geometry |
| Diagnostics | Measured vs unavailable stated explicitly | Reading an absent number as a zero |

## Node indexing

The worker indexes node locations for the **whole source file**, not only the
study area: a way that leaves and re-enters the boundary must have its
intermediate coordinates recognised as missing rather than silently dropped.

- A disk-backed `sparse_file_array` index is used when a scratch directory
  exists; `sparse_mem_array` remains for direct callers and tests.
- An existing sparse store is refused, because reusing one would mix two runs.
- Scratch and staging directories carry a run-ID marker, and cleanup verifies it
  before removal. An unmarked, foreign, or symlinked directory is never removed.

## Way geometry

A way with any missing or invalid coordinate is reported as `incomplete_locations`
and emits **no coordinates at all**. A shortened line could fall entirely outside
the boundary and be wrongly classified as out-of-area, which is why partial
geometry is never assembled.

`resolved`, `missing` and `invalid` reference counts are kept separate so the
diagnostics say which cause actually occurred. Endpoint containment is checked
before intersection, and an incomplete way has no membership verdict at all.

## Access filtering

Physical membership and routing permission are different questions:

- A restricted road stays in the physical graph, annotated with the evidence.
- Precedence is `motor_vehicle` over `vehicle` over `access`.
- Conditional expressions are preserved verbatim and never evaluated.
- A missing tag stays `unspecified` / `default_rules_required`, which is not
  the same as "allowed" or "denied".

## Attribute preservation

Required node tags cover traffic-control semantics (`highway`, `junction`,
`traffic_signals`, `traffic_signals:direction`, `crossing`) because those live on
nodes, not ways. Required edge attributes are `osmid`, `highway`, `length` and the
policy annotation.

Coverage is reported as counts of edges *with* each attribute. A signal inventory
reports both the node count and an explicit statement that completeness is
unknown.

## Graph invariants

The extracted graph must be directed and must preserve parallel edges; distinct
OSM ways between the same nodes must not be merged. Node `x`/`y` must be finite,
edge identities unique, and any edge geometry must join its endpoint node
coordinates within `1e-6` degrees. Self-loops and multiple components are
reported as observations, not treated as errors.

## Publication

Work happens in a sibling staging directory so the final step is one rename on
one volume. Publishing over an existing output is refused, and a failure discards
only the staging directory this run owns.

## Known GraphML serialization limitations

- OSMnx **omits** the `geometry` attribute when an edge is a straight segment
  between its endpoint nodes. An absent geometry therefore means "straight
  between its nodes", not "geometry lost". The coverage report separates the two
  counts so the distinction stays visible.
- Geometry is written as WKT at finite decimal precision, so a reload is compared
  with an absolute tolerance of `1e-6` degrees rather than bit-for-bit equality.
- Numeric attributes may reload as strings. Comparison normalizes scalar and list
  values before comparing, and list order is preserved rather than sorted away.
- Multigraph edge keys are preserved by the writer; the validator fails loudly if
  a key is lost.

## Diagnostics report

`extraction-report.json` (plus an optional `.md` view) is written into the staging
directory, so it is published with the graph it describes. Every section states a
measured value or says the value is unavailable, and the standing limitations are
repeated in each report. Writes are atomic and refuse to overwrite an existing
report.

## Test coverage

Stage 1 adds `tests/test_extraction/`:

| Module | Tests |
| --- | --- |
| `manifest` | 35 |
| `provenance` | 27 |
| `boundary` | 25 |
| `policy` | 32 |
| `nodeindex` | 26 |
| `geometry` | 28 |
| `access` | 16 |
| `attributes` | 18 |
| `graph` | 20 |
| `publication` | 14 |
| `graphml` | 21 |
| `report` | 18 |
| end-to-end pipeline | 9 |

Stage 1 adds 289 tests, taking the project total from 219 to 506 passing tests
(plus two host-restricted symlink skips).

All Stage 1 tests use synthetic inputs. The 415 MB Nepal PBF is never a test
dependency.

## Not performed in Stage 1

- No real `nepal-latest.osm.pbf` extraction was executed.
- No road graph was produced from real data, so no node, edge or signal count in
  this document is a Kathmandu measurement.
- No SUMO conversion was attempted; the graph is not claimed to be
  simulation-ready.
