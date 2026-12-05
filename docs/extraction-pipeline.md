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
