# Design note: M1-U2 stable-ID scheme + idmap

## Purpose
Stable, auditable identifiers linking OSM elements to SUMO network ids
to Unity object keys, stored per network as `idmap.csv` (Parquet only if
pyarrow is a dependency — it is, pyarrow 26.0.1 is present, but CSV is
the default portable form).

## ID format
`f8:<kind>:<source>:<native>`
- kind: edge | junction | lane | tls | vehicle | detector
- source: osm | sumo | unity
- native: the native identifier (OSM way id, SUMO edge id, Unity key)

Examples: `f8:edge:osm:123456:fwd`, `f8:junction:osm:987`, `f8:tls:sumo:J42`,
`f8:edge:sumo:-123456:0` (lane 0 of reversed edge).

## Module: src/traffic_twin/stable_ids.py
- `StableId` dataclass: kind, source, native, plus `to_string()` / `from_string()`.
- `IdMap` dataclass: rows of {osm_id, osm_kind, sumo_id, unity_key, f8_id} plus
  `add()`, `lookup_by_sumo()`, `lookup_by_unity()`, `to_csv()` / `from_csv()`.
- Bijectivity rule: each SUMO edge id maps to exactly one OSM way (forward/reversed
  suffix preserved); duplicate OSM ways stay distinct (parallel edges).
- `validate(network_edges)` asserts: every converted edge has an idmap row; the
  f8->row mapping is bijective on sumo_id where required.

## Tests (tests/test_stable_ids.py)
- `to_string`/`from_string` round-trip for each kind.
- Bijectivity: no two rows share the same sumo_id; every edge covered.
- Unknown kind raises; empty native raises.
- CSV write/reload preserves all fields.

## Honesty
idmap covers converted-network edges only; it is not a claim about real-world
road coverage until M3 converts a real Kathmandu graph.
