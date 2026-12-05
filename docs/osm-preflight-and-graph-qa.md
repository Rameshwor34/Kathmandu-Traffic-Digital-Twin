# OSM extraction preflight and road-graph QA

## Purpose and scope

`scripts/osm_preflight.py` verifies pinned source/configuration metadata and
optionally analyzes an already-existing GraphML file. It does not invoke the
extractor. With no `--graphml` argument, extraction and graph QA are both
reported as `NOT_RUN`.

The preflight reads the complete PBF only to calculate its pinned MD5 and
SHA-256 checksums. It does not parse OSM records, count nodes or ways, or
estimate index storage from a guessed node count. A checksum match proves
file identity against the pin, not that extraction or graph validation
succeeded. Every report carries an explicit `operations` block
(`preflight_executed`, `pbf_hashed`, `pbf_parsed`, `extraction_executed`,
`graph_qa_executed`) so hashing is never mistaken for parsing.

## Input and configuration requirements

Required inputs:

- `--pbf`: an existing, readable, non-empty PBF given as a non-symlink regular
  file, with an exact 32-hex-character MD5 pin supplied by
  `--expected-pbf-md5`.
- `--boundary`: an existing GeoJSON/vector boundary given as a non-symlink
  regular file whose SHA-256 matches the pin in
  `configs/network/network.yaml`.
- `--output-dir`: a **new** path that is only checked, never created. It is
  rejected when it exists, is a symlink, collides with the source PBF or
  boundary, sits inside `datasets/external/`, or has a sibling
  `.<name>.staging-*` directory left by an earlier run.

Configurations validated by the preflight (read-only):

- `configs/network/network.yaml` must load under the project's safe YAML
  loader and pass cross-config consistency validation.
- `dataset_metadata` must be readable and must agree with the boundary pin:
  `feature_filter`, OSM relation `12394677`, pilot scope
  (`represents_full_kathmandu_valley: false`), byte size, and the measured
  municipal area.
- `configuration_fields` requires `study_area.name`,
  `study_area.boundary.{path,sha256,geometry_crs,area_km2_epsg32645}`,
  `coordinate_reference_systems.{geographic,projected}`, and
  `osm_extraction.road_selection_policy`.
- `configuration_crs` parses both configured CRS values with PyProj and
  requires the `geographic` entry to be geographic and the `projected` entry
  to be projected. Malformed or wrongly typed CRS values fail.

No directory is created and no file is modified during validation; only the
`--reports-dir` is created (and only when a report is actually written).

## Checksum and provenance statuses

| Situation | Check | Status |
|---|---|---|
| PBF MD5 equals the pin | `source_pbf_checksum` | `PASS` |
| PBF MD5 differs from the pin | `source_pbf_checksum` | `FAIL`, message says it does not match |
| No usable MD5 pin supplied | `source_pbf_checksum`, `source_pbf_pin` | `FAIL`, message says identity could not be verified |
| PBF unreadable while hashing | `source_pbf_checksum` | `FAIL`, message says hashing failed |
| Boundary SHA-256 equals the pin | `boundary_checksum` | `PASS` |
| Boundary SHA-256 differs | `boundary_checksum` | `FAIL`, message says it does not match |
| No usable boundary SHA-256 pin | `boundary_checksum` | `FAIL`, message says the pin is not configured |
| Boundary unreadable while hashing | `boundary_checksum` | `FAIL`, message says hashing failed |

SHA-256 of the PBF is always recorded as the stronger integrity fingerprint;
the MD5 pin is retained because the project's historical Geofabrik provenance
is recorded as MD5. Checksums are streamed in 1 MiB chunks.

## Disk-space semantics

`available_disk_space` always reports the measured free bytes of the nearest
existing parent directory. The extraction footprint is reported as
`required_footprint_estimate: "NOT_AVAILABLE"` because the preflight does not
scan the PBF. Therefore:

- `--minimum-free-bytes` supplied and satisfied: `PASS`.
- `--minimum-free-bytes` supplied and not satisfied: `FAIL`.
- `--minimum-free-bytes` omitted: `WARNING`. The measured free space is real
  but cannot be compared with an unknown requirement. This warning is
  intentional and must not be removed to manufacture a `PASS`.

## Running preflight

Run from the repository root with the project virtual environment:

```powershell
.\.venv\Scripts\python.exe scripts\osm_preflight.py `
  --pbf datasets\external\osm\kathmandu-metropolitan-pilot\nepal-latest.osm.pbf `
  --boundary datasets\external\boundaries\bagmati.geojson `
  --expected-pbf-md5 4f0ff4792fa5af080d25efc65c215ab2 `
  --output-dir datasets\processed\kathmandu-pilot-output `
  --reports-dir reports\osm-readiness
```

`--output-dir` is checked for collisions and must be new; preflight does not
create it. JSON and Markdown reports use a unique run ID and refuse to
overwrite files. The reports directory is created if needed. A warning is
expected when no minimum free-space threshold is supplied: available disk
space can be measured, but total extraction requirements are unknown without
scanning PBF contents.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Preflight `PASS` or `WARNING`, and graph QA (when requested) is not `FAIL` |
| `2` | Preflight `FAIL`, or an argument-parser error (argparse also exits `2`) |
| `3` | Preflight did not fail but the supplied GraphML failed graph QA |

A warning is deliberately not an error: unknown total disk requirements and
review-only graph findings are reported without failing the command. The
stdout JSON summary always prints `preflight_status`, `extraction_status`,
`graph_qa_status`, `validation_status`, the `operations` block, and the paths
of both written reports.

To explicitly run QA on a specific existing GraphML, add `--graphml
<path-to-graph.graphml>`.
 This reads that graph but still does not run OSM
extraction. The report records its size and SHA-256, and hashes it before and
after loading to detect changes during QA. Selecting a graph is an explicit
user decision; historical ignored graph files are not treated as authoritative
or as results of the current extractor.

## Readiness report semantics

- `preflight.status` is `PASS`, `WARNING`, or `FAIL` based on input pins,
  configuration, destination safety, dependencies, and available-space
  checks.
- `extraction.status` and the top-level `validation_status` remain
  `NOT_RUN`. This command never starts the extraction worker.
- `graph_qa.status` is `NOT_RUN` unless `--graphml` was supplied. When run,
  it independently reports `PASS`, `WARNING`, or `FAIL`.
- A preflight warning is not an extraction failure. For example, unknown
  total disk requirements remain a warning rather than a guessed estimate.
- JSON retains complete structured checks and findings. Markdown provides a
  summary and bounded diagnostic list.

## Graph QA checks

The reusable, non-mutating `traffic_twin.network.qa.analyze_road_graph`
function checks:

- **Integrity:** graph type and non-empty structure; node identifiers;
  missing node `x`/`y` attributes counted separately from non-finite or
  out-of-range coordinate values; CRS presence/validity and configured CRS
  agreement; edge endpoints; required `osmid`, `highway`, and `length`
  attributes; positive finite lengths (zero, negative, missing, and
  non-finite are counted separately); geometry type, validity, finite
  coordinates, and agreement between geometry endpoints and node coordinates.
  Geographic coordinate ranges are enforced only for a geographic CRS;
  projected metric coordinates are not range-checked as longitude/latitude.
- **Spatial consistency:** transforms graph coordinates to the supplied
  boundary CRS, reports edge/node bounds and outside-area features, and
  separately counts boundary-crossing edges. A crossing edge and its outside
  endpoint are treated as expected when `truncate_by_edge` is enabled;
  otherwise crossing edges and outside endpoints are flagged for review.
  Edges entirely outside the study area are reported for review and are not
  deleted. If edge geometry is missing, an endpoint chord is used for spatial
  comparison only; the graph is not modified and the missing geometry remains
  a warning.
- **Connectivity:** weak and strong component sizes, isolated nodes, dead
  ends, junction-degree distribution, directed sources/sinks, and reciprocal
  directed-edge fraction. An *isolated node* is one with zero distinct
  neighbours in the undirected projection of the graph's edges (a self-loop
  counts as one neighbour). Weak components are used for directed graphs and
  are never replaced by an undirected conversion of the graph itself. Components and dead ends are descriptive; they are
  not automatically classified as errors because islands, barriers, and
  network modeling choices can be legitimate.
- **Attributes:** required-attribute completeness rates, OSM highway class and
  length summaries, one-way values, and presence of access and conditional
  access tags. Missing access tags are not interpreted as permission.
- **Access policy:** re-evaluates scalar OSM tags using the existing
  `kathmandu_mixed_motor_vehicle_v1` policy; compares stored policy annotations
  when present; and reports physical graph membership separately from derived
  policy membership, access status, routing scope, and conditional review.
  This is not a final routing authorization and does not evaluate conditional
  expressions.

Parallel directed edges are counted and retained as legitimate multigraph
features, not treated as duplicates or integrity failures. Unexpected outside
edges/nodes, missing optional tags, unknown access, disconnected components,
and absent geometries produce review findings rather than destructive
corrections.

## Test coverage

Synthetic, offline tests cover both modules; no test downloads or scans the
real Nepal PBF. Preflight tests use a synthetic GeoJSON polygon whose pin,
byte size, CRS, and measured EPSG:32645 area are computed from the fixture
itself, so no real dataset is required. Covered cases:

- Preflight: missing PBF/boundary, empty PBF with a matching empty MD5,
  matching and mismatched MD5 pins, unusable pin, wrong declared boundary
  CRS, boundary checksum mismatch versus unconfigured pin, null geometry,
  required-field and CRS validation, staging collisions, source/output
  collisions, insufficient and satisfied minimum free space, unknown
  footprint, operations flags, deterministic JSON/Markdown, non-finite JSON
  rejection, non-overwriting writes, staging-file cleanup, and CLI exit codes
  `0`/`2`/`3` plus argument-parser errors.
- Graph QA: empty and invalid inputs, directed and undirected graphs,
  parallel edges, self-loops, isolated nodes, missing versus invalid node
  coordinates, missing/empty/invalid geometry types, non-finite geometry
  coordinates, zero/negative/missing lengths, missing CRS and CRS mismatch,
  missing study area, boundary crossings with and without truncation, edges
  fully outside the area, projected-graph transformation, access and
  conditional-access statistics, stale policy annotations, graph
  immutability, and determinism across repeated runs and edge insertion
  order.

## Current evidence boundary

The readiness tool was run against the pinned local PBF and boundary using
metadata/configuration checks and full-file checksums only. The PBF was not
parsed or scanned; extraction was not run; graph QA was not run against a
current extraction. The output disk check measured free space but did not
claim an estimated total footprint. Kathmandu Metropolitan City remains a
municipal graph-QA pilot, not a Kathmandu Valley boundary.

Graph QA has only been exercised on synthetic NetworkX/OSMnx graphs. Its
real-graph behaviour, including access-policy statistics for the municipal
network, remains unverified until an authorized extraction produces a graph.
Policy statistics describe OSM tag metadata; they are not evidence of
real-world traffic regulation or physical accessibility.
