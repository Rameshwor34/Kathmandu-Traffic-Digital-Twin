# SUMO conversion and simulation foundation

This document describes the Stage 3 (Phase 4) package `src/traffic_twin/sumo/`.

**Status update (M4-M6, 2026-12-10):** SUMO 1.29.0 is now installed in the
project `.venv` (eclipse-sumo). netconvert conversion (M4), headless smoke
runs (M5) and the seeded synthetic demand baseline (M6) have all executed
against the real binary; see `docs/CHECKPOINT.md`. The Stage-3 text below
is retained as the foundation description, except its runtime-status
claims, which this note supersedes. No result is calibrated or observed
traffic.

## The four things this pipeline keeps apart

| Kind of fact | Where it comes from | How it is labelled |
| --- | --- | --- |
| Network geometry and topology | The extracted road graph | Converted; source OSM ids preserved |
| Road attributes | OSM tags on the way | `lanes_origin`/`speed_origin` = `observed` |
| Lanes, speeds, priorities | A declared modelling policy | `default` or `assumed` |
| Traffic demand | A synthetic generator | `source: synthetic`, `observed: false` |
| Signal timings | Nowhere | Not produced at all |
| Simulation results | A run, if one happens | Only on a `COMPLETED` result |

## Stage order

```
graph ─► junctions ─► edges ─┬─► connections ─┐
                             └─► signals ─────┴─► network ─► XML ─► validation
                                                        │
synthetic demand ─► route file ─► simulation config ─────┴─► runner ─► NOT_RUN or metrics
```

`pipeline.convert_graph()` wires the conversion half and returns each intermediate,
so a caller can inspect warnings per stage rather than only the final network.

## Environment assessment

`compatibility.probe_environment()` resolves `sumo`, `netconvert` and `duarouter`
on `PATH`, runs each with `--version`, and parses the version from its own output.
It never installs, downloads or assumes. Three outcomes exist:

- `AVAILABLE` — both required tools exist with readable versions in the supported
  major line (SUMO 1.x),
- `NOT_AVAILABLE` — a required tool is missing, or a version could not be read,
- `UNSUPPORTED_VERSION` — a tool exists outside the supported major versions.

`require_simulation_available()` raises `SimulatorUnavailable` for anything but the
first, so a caller cannot silently continue into a run that would fail.

## Junction mapping

One graph node becomes one SUMO junction, unless it has no usable coordinate, in
which case it is excluded and reported as `missing_coordinate` — a node is never
placed at a guessed position.

Coordinates are transformed to `EPSG:32645` metres. A geographic graph stays in
degrees; writing degrees into a SUMO network would produce a network five orders of
magnitude too small, so the projection is explicit and its target is recorded in
the network provenance.

Signal nodes carry `highway=traffic_signals` and become junctions of type
`traffic_light`.

## Edge mapping

One directed graph edge becomes one SUMO edge. Parallel ways therefore stay
separate, both directions of a two-way street stay separate, and every edge id
contains its source `osmid`, direction, node pair and key.

Geometry is transformed and measured in metres. An edge whose geometry is missing
falls back to a straight segment between its junction coordinates; an edge whose
measured length is not finite or not positive is excluded and reported as
`invalid_geometry` rather than given an invented length.

## Lane and speed policy

Three origins, always recorded:

- `observed` — a `lanes` or `maxspeed` tag on that edge,
- `default` — a per-class default from `LaneSpeedPolicy`,
- `assumed` — the fallback when the class is unknown.

`maxspeed` parsing accepts a bare number, `km/h` or `mph`; values like `none`,
`signals` or `walk` are **not** treated as observed speeds. Lane counts outside
1–6 and speeds outside 1–130 km/h are rejected as unparseable rather than clamped
silently. Speeds are written in m/s, which is what SUMO expects.

Every policy-derived lane count or speed also emits one
`lane_policy_default_applied` warning per edge, so a report can count how much of
the network rests on assumption.

## Connections

A connection is generated only where graph topology allows it: an edge arriving at
a junction may continue onto an edge leaving that junction. Geometric proximity is
never used, so two nearby roads with no shared node produce no movement.

OSM turn-restriction relations are not read by this extraction. Every network with
connections therefore carries one `turn_restrictions_unsupported` warning stating
that a generated connection is a possible movement in the converted network, not a
verified legal turn. Lane-level turning geometry is not modelled: connections join
lane 0 to lane 0. U-turns are kept by default, because dropping them would be its
own unsupported claim; `include_uturns=False` removes them and says so.

## Signals

The conversion produces the two facts OSM carries: the signal location and the
signal-controlled junction. It does **not** produce a cycle length, phase split,
offset or stage count, because those are operator data OSM does not contain.

A `SumoTrafficLight` may only hold phases if it is labelled `synthetic`, and a
`SignalProgram` may only be constructed with `source="synthetic"`. A supplied
program must match the number of controlled links at that junction, checked
against `connections_by_junction`; a mismatch raises rather than writing a program
that would not load.

Without a program, the report records `signal_program_unavailable` and the
`tlLogic` element is written empty, which `validation` surfaces as a warning, not
an error.

## Serialization

`writer.write_network()` writes `<net>` XML with:

- a `<location>` element recording the converted boundary,
- edges sorted by id with `<lane>` children carrying length and speed,
- junctions, signal programs and connections in stable order,
- fixed numeric precision (three decimals, trailing zeros trimmed),
- attributes escaped by the XML library,
- a sibling temporary file and an atomic `os.replace`, so a failed write cannot
  truncate an existing network,
- refusal to overwrite unless `overwrite=True`.

## Validation

`validation.validate_network_xml()` parses the produced file and checks: XML
well-formedness, the `<net>` root, presence of `<location>`, unique junction and
edge ids, finite junction coordinates, edge endpoints naming junctions in the file,
contiguous lane indices from 0, positive lane length and speed, connection
references naming existing edges and existing lanes, `tlLogic` naming an existing
junction, positive phase durations, non-empty phase states and phase-state length
matching the junction's controlled links.

This is **not** SUMO validation. Every report carries that statement, because the
two are not interchangeable: only `netconvert --sumo-net-file` or `sumo` parsing
the network proves SUMO accepts it.

## Synthetic demand

`DemandScenario` requires `observed=False`; setting it true raises, because there is
no observation source to justify it. A scenario declares vehicle types, routes with
explicit departure times, a window, a seed and a provenance block labelled
`source: synthetic`. Route files are rendered deterministically and routes are
sorted by departure time.

`scenario.unknown_edges(network)` reports routes that name edges the converted
network does not contain, which is the check that stops a scenario being attached
to the wrong network.

## Simulation configuration

`SimulationConfig` pins the network and route files, begin, end, step length (one of
0.1, 0.2, 0.25, 0.5, 1.0), seed, scenario id and output names. `fingerprint()` is a
SHA-256 over those values only — provenance notes are excluded so a comment change
does not look like a configuration change. `require_inputs()` refuses to proceed
when either input file is missing.

## Runner

`runner.run_simulation()`:

- resolves SUMO from the compatibility result, or from an explicit executable path
  that must exist,
- requires a written `.sumocfg` file rather than assembling arguments inline,
- refuses a missing network or route file before starting anything,
- executes with a timeout, capturing stdout, stderr and the exit code,
- returns `NOT_RUN` without starting a process when SUMO is unavailable, with the
  reason recorded,
- returns `FAILED` for a non-zero exit and `TIMED_OUT` when the timeout fires
  (`subprocess.run` terminates the child, so no orphan is left behind),
- ingests `tripinfo.xml` only for a `COMPLETED` run.

`SimulationResult` enforces the honesty rule at the type level: metrics may only
exist on a `COMPLETED` result, a completed result must name its metrics source and
record the command it ran, and every other status must hold `metrics=None`.

## Test coverage

| Module | Tests |
| --- | --- |
| `compatibility` | 9 |
| `network_schema` | 18 |
| `junctions` | 12 |
| `lane_policy` | 25 |
| `edges` | 13 |
| `connections` | 8 |
| `signals` | 10 |
| `writer` | 12 |
| `validation` | 14 |
| `demand` | 15 |
| `simulation_config` | 12 |
| `runner` | 15 |
| end-to-end | 10 |

Stage 3 adds 173 tests, taking the project total from 659 to 832 passing tests.

The runner tests use a stand-in executable (non-zero exit) to exercise the failure
path, and a Windows batch stand-in to exercise result ingestion. Both are labelled
as stand-ins; neither is a SUMO run.

## Not performed in Stage 3

- No SUMO installation, and therefore no `netconvert` or `sumo` validation of any
  generated network.
- No simulation: every runtime result in this stage is `NOT_RUN`.
- No conversion of a real Kathmandu graph — the real-PBF extraction is still
  unauthorized, so every graph in these tests is synthetic.
- No calibrated demand, no observed signal timings, no measured traffic.
