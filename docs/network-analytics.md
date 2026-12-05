# Road-network analytics

This document describes the Stage 2 (Phase 3) analytics layer in
`src/traffic_twin/analysis/`. It describes implemented behaviour only.

## What this layer is, and is not

It is a reusable set of functions that describe the structure of an
OSM-derived road graph: connectivity, node topology, road classes, directionality,
structural criticality, centrality, spatial coverage, traffic-control inventory
and access metadata.

It is **not** a traffic analysis. No metric here is a traffic count, a travel
time, a capacity, a congestion level or an observed flow. A graph property is not
a traffic measurement, and the report repeats that limitation in every document it
writes.

## Package layout

| Module | Responsibility |
| --- | --- |
| `contracts.py` | Metric/status contracts, graph requirements, fingerprinting, report assembly |
| `connectivity.py` | Weak/strong components, isolated nodes, directed reachability |
| `topology.py` | Degree, intersection candidates, dead ends, self-loops, parallel pairs |
| `classification.py` | Road classes by edge count and projected metric length |
| `directionality.py` | Declared vs graph directionality, potential movements |
| `vulnerability.py` | Articulation points and bridges on a documented projection |
| `centrality.py` | Degree, betweenness (exact or sampled) and PageRank |
| `spatial.py` | Extent, geometry completeness, boundary containment, length concentration |
| `control.py` | Traffic-signal inventory and GraphML retention check |
| `access_analysis.py` | Access metadata assessment without a binary verdict |
| `reporting.py` | Deterministic JSON/Markdown report generation |
| `cli.py` | `network-analytics` command-line interface |

Every analyser is a pure function of the graph. Nothing mutates the input, and
the end-to-end test asserts that explicitly.

## Metric contract

Every number is a `MetricResult` with four mandatory facts:

| Field | Purpose |
| --- | --- |
| `value` | The measurement |
| `status` | `OK`, `WARNING` or `NOT_AVAILABLE` |
| `method` | `exact`, `estimated` or `not_computed` |
| `parameters` | What the number depends on (projection, seed, limit, CRS) |

Three rules are enforced by construction, not by convention:

1. A `NOT_AVAILABLE` metric **must not carry a value**. Reporting a number for an
   unmeasured quantity is how fabricated results enter a dataset.
2. An `estimated` metric **must record its approximation** in `parameters`.
3. A value must be finite; `NaN` and infinity are rejected.

## Semantics that are deliberately kept apart

- **Weak vs strong connectivity.** Weak connectivity ignores direction; strong
  connectivity follows it. One-way systems routinely make a weakly connected
  network strongly disconnected.
- **Graph degree vs intersection.** An intersection candidate is a node with at
  least three distinct neighbours. Simplification, dual carriageways and short
  internal ways all change how a junction appears, so a candidate is never called
  a physical intersection.
- **Potential movement vs legal turn.** OSM turn-restriction relations are not
  read by the extraction, so an incoming/outgoing edge pair is a *potential*
  movement, not a permitted one.
- **Structural criticality vs traffic disruption.** Removing an articulation point
  splits the graph. That says nothing about real redundancy, demand, or whether
  the node is a junction.
- **Geographic proximity vs connectivity.** Two roads can be metres apart and
  share no topological path.
- **Missing access metadata vs permission.** An untagged road is `unspecified`,
  which is neither open nor closed. No binary accessibility label is produced.
- **Signal inventory vs completeness.** The count is what the source contained.
  Completeness is unknown, and no signal program or timing is derived.

## Projections are always named

Some algorithms require a simple undirected graph. Where that is necessary:

- the projection is built separately with `simple_undirected()`,
- the metric records `projection: simple_undirected` in its parameters,
- the documented consequence is stated (direction and parallel edges collapse).

One consequence is worth repeating: duplicating an edge does **not** remove a
bridge in these metrics, because the projection collapses parallel edges. A real
second *route* would; a parallel edge to the same neighbour would not.

## Approximation policy

Betweenness centrality is exact only up to `EXACT_BETWEENNESS_LIMIT` (1000 nodes).
Above that it samples `DEFAULT_SAMPLE_SIZE` (256) sources with a fixed seed and is
reported as `estimated` with `sample_size`, `seed` and `exact_limit` attached. The
report JSON cannot express this value as exact.

PageRank is implemented as an explicit power iteration rather than delegating to a
solver that requires SciPy, which is not a dependency of this project. Damping
(`0.85`), iteration limit (`200`) and tolerance (`1e-10`) are recorded with the
metric, and failure to converge raises rather than returning an unconverged
vector.

## Determinism

- Section metrics and top-node lists are sorted.
- Floats are rounded to nine decimals in serialized output.
- Reports exclude nothing that affects the numbers, and `report_fingerprint()`
  excludes only `created_utc`, so two runs over the same graph and configuration
  produce the same fingerprint and byte-identical JSON.
- The end-to-end test writes two reports to disk and compares the bytes.

## Graph fingerprint

`graph_fingerprint()` is a SHA-256 over each node's identity and its `x`, `y`,
`highway` values, and each directed edge's identity plus `osmid`, `highway`,
`length` and `oneway`. Those are the attributes the analyses actually depend on, so
a fingerprint change means a result can have changed. Unrelated attributes are
excluded deliberately.

## Reports

`build_analytics_report()` produces one JSON document:

- `analysis_schema_version` (pinned at 1),
- `graph` shape and fingerprint,
- `sections` with per-metric status and method,
- `configuration` and `software`,
- `limitations` (the standing statements above),
- `section_order`.

`write_analytics_report()` writes `network-analytics.json` and an optional
Markdown view atomically, and **refuses to overwrite** an existing report unless
`overwrite=True`. A later run cannot quietly replace earlier evidence.

## Command line

```bash
python scripts/network_analytics.py path/to/drive.graphml \
    --output-dir path/to/reports \
    --section connectivity --section topology
```

Exit codes:

| Code | Meaning |
| --- | --- |
| 0 | Report written |
| 2 | Invalid arguments, or the graph could not be read |
| 3 | Report destination already populated |

The default output directory is `reports/` beside the graph, never the graph's own
directory root.

## Test coverage

`tests/test_analysis/` adds:

| Module | Tests |
| --- | --- |
| `contracts` | 22 |
| `connectivity` | 13 |
| `topology` | 10 |
| `classification` | 12 |
| `directionality` | 10 |
| `vulnerability` | 9 |
| `centrality` | 10 |
| `spatial` | 9 |
| `control` | 12 |
| `access_analysis` | 11 |
| `reporting` | 15 |
| `cli` | 9 |
| end-to-end | 11 |

Stage 2 adds 153 tests, taking the project total from 506 to 659 passing tests.

All analytics tests use synthetic graphs. Some are serialized to GraphML and
reloaded first, so the tested path is the one a real artifact takes.

## Not performed in Stage 2

- No analytics were run against a real extracted Kathmandu graph, because the
  real-PBF extraction has not been authorized.
- No claim about Kathmandu connectivity, junction counts, road lengths or signal
  inventory is made anywhere in this document.
