# Methodology

This is the research method for the KTDT paper. It describes what has been built (S1 to S7) and
what is planned (S8 to S9), and it marks each part as **done**, **planned** or **assumed**. It adds
no results: the statistical controller comparison (S8) has not been run yet.

Sources inside this repository: `docs/PLAN.md`, `docs/DECISIONS.md` (ADR S3 to S7),
`configs/sumo/kathmandu_net.yaml`, `configs/experiments/s6_corridor.yaml`,
`configs/demand/demand.yaml` and `configs/control/control.yaml`. Literature is cited by the ids in
[`../literature_review/papers.csv`](../literature_review/papers.csv).

## 1. Research question and claim scope

**Question.** On a reproducible, provenance-tracked SUMO model of a Kathmandu corridor, does the
ranking of signal controllers (fixed-time, Webster, actuated, max-pressure; RL later) stay the same
when the demand changes?

**Why this question.** Real signal timings and turning counts for Kathmandu are not public, and the
demand in this model is synthetic. A claim about absolute delay in Kathmandu would need calibration
data the project does not have. A claim about whether controller rankings are robust to demand
uncertainty does not need it, provided the demand range is wide and stated.

**What the paper may claim** (from `docs/PLAN.md`, S8 and S9):

- How each controller ranks under each tested demand condition, with confidence intervals.
- Whether the ranking is stable across conditions (Kendall's tau).
- That the testbed (network build, provenance, configs, seeds) is reproducible.

**What it may not claim:**

- Real-world accuracy or calibration, until observed counts exist.
- That the corridor is signal-controlled today, until the field check says so.
- Any traffic forecasting result on synthetic demand (a model would only learn the generator).

## 2. Study area (done, S3)

- The union of five municipalities: Kathmandu, Lalitpur, Bhaktapur, Madhyapur Thimi and Kirtipur.
- Area 117.948 km² in EPSG:32645 (UTM 45N), plus a 500 m buffer (159.983 km² buffered).
- Pinned file: `configs/boundaries/kathmandu_valley_5mun.geojson`, checked by
  `scripts/create_valley_boundary.py --check` and a test on its SHA-256 and area.
- Changing the study area needs the owner's approval.

## 3. Data and provenance (done, S4)

| Layer | Source | Status |
|---|---|---|
| Road network | OpenStreetMap, Geofabrik Nepal extract, pinned PBF | Real |
| Terrain | Copernicus GLO-30 DSM, 30 m | Real |
| Imagery | Sentinel-2 L2A, tile S2A_45RUL_20241227 | Real |
| Buildings | OSM footprints, 233,825 kept; heights mostly estimated (223 observed) | Real footprints, estimated heights |
| Signal programs | netconvert defaults | **Synthetic** |
| Demand | Poisson gateway-to-gateway trips with assumed weights (S6) | **Synthetic** |
| Vehicle mix | motorcycle 0.45, car 0.25, tempo 0.10, bus 0.10, truck 0.10 | **Assumed**, not measured |

Every derived file carries a provenance record, and every counted file is labelled real, synthetic
or superseded. OSM completeness varies by place (barringtonleigh2017osm), so OSM attributes are
treated as evidence, not truth.

## 4. Network model (done, S5 and S5b)

Built with OSMnx (boeing2017osmnx) and SUMO netconvert 1.29.0 into
`data/derived/valley_sumonet_v2/`. Kathmandu-specific rules (ADR S5b, `configs/sumo/kathmandu_net.yaml`):

- **Speed limits.** Trunk and primary 50 km/h, secondary 40, tertiary/unclassified/residential 30,
  living street, service and track 20. The 50 km/h value is the police limit on major valley roads;
  the lower values are assumptions for narrow streets. An OSM `maxspeed` wins but is capped at 50.
- **Service roads** open to cars, taxis and motorcycles at 20 km/h; buses and trucks stay off.
  Private and restricted ways are closed explicitly (238 ways, plus 5 for motorcycles only).
- **Turn restrictions** restored from the pinned PBF: 55 usable. The build fails if a banned turn
  remains possible.
- **Durbar Marg signal** added from published evidence by merging its 8 micro-nodes.

Audit of the v2 network (quote only "real" elements, never SUMO's internal ones):

| Measure | v2 |
|---|---|
| Real junctions / edges | 31,414 / 76,234 |
| Edges cars can use | 96.9 % |
| Largest strongly connected part (cars) | 99.1 % |
| Signal controllers | 48 |

Known limits: lane counts are tagged on only 8.2 % of road length, and OSM misses some turn bans.
The 47 OSM signal nodes form 26 groups at a 60 m radius, so never report "47 signalised intersections".

## 5. Experimental corridor (done, S5b; field status unverified)

Corridor `narayanhiti_north`, west to east:

| Junction | SUMO id | Signal evidence | Published timing |
|---|---|---|---|
| Keshar Mahal (Kanti Path / Tridevi Sadak) | `313286659` | OSM signal tag; published study | 115 s cycle, 5 phases |
| Durbar Marg | `durbar_marg` | Published study only | 116 s cycle, 3 phases |
| Narayanhiti Path / Hattisar Sadak | `31151322` | OSM signal tag | none |
| Sama Marg | `296319783` | OSM signal tag | none |

Published timings come from Bajracharya and Dhungel (2023) and are labelled `published`, not
`observed`. Every junction has `field_status: unverified` until the field check in
[`../data_collection_protocol/`](../data_collection_protocol/) is done. If two or more junctions are
not operating, the study stays valid as a what-if analysis, and the paper must say so.

## 6. Demand design (generator done in S6; full sweep planned, S8)

Demand is the controlled source of uncertainty in this study. All of it is **synthetic**.

- **Generator:** `traffic_twin.experiments.demand`. Vehicles arrive as a Poisson process at the main
  roads that cross the corridor subnetwork's boundary (12 entries, 12 exits). Each picks an exit with
  a weight of road class × lanes × OD-pattern multiplier, and follows the free-flow shortest path.
  All weights are **assumed**. It replaces the earlier random-walk generator, whose trips were short
  walks and not journeys across the corridor.
- **Factors:** demand level (total vehicles/hour entering) and OD pattern. Demand matters by its
  pattern as well as its volume (wang2012roadusage, colak2016congested), so both are varied.
- **Pilot values** (`configs/experiments/s6_pilot.yaml`): 1,000 to 3,000 vehicles/hour in steps of 500;
  patterns `balanced`, `north_south` and `to_centre`. They were chosen to bracket the saturation
  found with placeholder timings, not from counts. S8 may extend them.
- **Pairing:** the routes of a (pattern, level, seed) are computed once, so every controller gets
  byte-identical traffic. The cost is that drivers never re-route around congestion.
- **Seeds:** at least 10 per condition in S8, shared across controllers. The pilot uses 3 (42, 43, 44).
- **Vehicle mix:** the assumed mix above, held fixed in the main sweep. Mix sensitivity is a
  candidate ablation (`experiments/ablations/`).
- **Later, with observed counts:** replace or anchor the synthetic demand with OD estimation from
  turning counts (osorio2019od, krishnakumari2020od) and report calibration separately.

## 7. Controllers (baselines done, S7)

All baselines run on the same corridor, the same stages (the green phases of the network program) and the
same clearance: 3 s yellow, 2 s all-red, 6 s minimum green. These times are **assumed**. netconvert's own
program is kept as a reference called `placeholder`; it is not a baseline.

**Fixed-time.** One plan per junction for all demand conditions: the published cycles (115 s, 116 s)
where known, 90 s elsewhere, splits in proportion to the placeholder greens.

**Webster.** Cycle and splits from the expected flows of each demand condition (Webster 1958):

```
C0  = (1.5 L + 5) / (1 - Y)          L = total lost time per cycle (s), here the clearance times
Y   = sum over stages of y_i          y_i = critical lane flow ratio q_i / s_i of stage i
g_i = (C - L) * y_i / Y               green of stage i, at least the minimum green
```

C is C0 limited to 150 s. Saturation flow is 1,800 vehicles/hour/lane, and 50 % of that for yielding
turns (**assumed**). The flows come from a separate design sample, so Webster knows the average demand
but not the arrivals of the seed it is tested on. The code reproduces two published worked examples.

**Actuated.** SUMO's built-in gap-based logic: green between 6 and 60 s, ending when no vehicle arrives
within 3 s.

**Max-pressure** (Varaiya 2013), acyclic. Every 5 s after the minimum green, serve the stage with the
largest pressure:

```
pressure(stage) = sum over movements (i -> j) of  lanes_ij * (x_ij - sum_k r_jk * x_jk)
```

x_ij counts vehicles within 150 m that will make movement i -> j, and r_jk is the observed share turning
to k on the next road. Roads leaving the corridor count as empty. It assumes perfect detection of vehicles
and their next turn, which Kathmandu does not have.

**Settings matter.** In S7 max-pressure's rank near saturation changed with its decision interval, so S8
tunes every controller by one rule, on seeds that are not reported.

**RL (later).** Disabled (`reinforcement_learning.enabled: false`). It starts only after the four
baselines are complete and compared. Candidates: DQN, PPO, multi-agent PPO. Strong classical
baselines come first (zhang2022expression), and any RL result must report all seeds
(henderson2018matters, agarwal2021precipice).

**Safety rules for every controller** (`configs/control/control.yaml`): conflict-free phases, minimum
green, yellow and all-red clearance enforced; invalid actions rejected; fixed-time as fallback.

## 8. Simulation protocol (done, S6)

- SUMO 1.29.0 on a subnetwork cut from v2: the corridor plus about 350 m on each side, 371 junctions
  and 813 edges, with only the four corridor signals. The build fails unless signal programs,
  controlled connections, speeds and permissions equal the valley network. Traffic cannot divert
  around the area.
- One run = controller × OD pattern × demand level × seed, defined by a config file.
- Deterministic output paths plus a manifest (config hash, network SHA-256, SUMO version, code hash).
- 600 s warm-up, 1,800 s measured, 1,200 s drain while demand continues.
- **Warm-up check** (`scripts/check_warmup.py`). With placeholder timings the load settles within
  600 s at 1,000 and 1,500 vehicles/hour, except one `to_centre` seed at each level. From 2,000 up it grows for the
  whole run, so no steady state exists and no warm-up length creates one. Steady and oversaturated
  conditions are therefore reported separately, and the check is repeated per controller.
- Teleports are counted per run. A run with teleports in the window is flagged, not silently kept.

## 9. Metrics (done, S6)

- **Mean and 95th-percentile delay** per vehicle: time loss plus departure delay, over all vehicles
  *scheduled* in the measured window. Vehicles still driving, or never able to enter, are included
  with their delay so far (a lower bound) and counted. Averaging finished trips only would reward a
  controller that blocks traffic.
- **Queue:** vehicles below 0.1 m/s within 150 m upstream of a signal, per junction and in total.
- **Throughput:** vehicles leaving the subnetwork in the window, per hour.
- **Travel time** (finished trips only), **teleports** and **collisions**.

Number of stops and emissions, listed in `configs/control/control.yaml`, are not measured yet.

## 10. Statistics (planned, S8)

Following demsar2006stats, henderson2018matters and agarwal2021precipice:

1. **Per condition:** mean and 95 % confidence interval over seeds for each controller and metric
   (bootstrap over seeds; the exact method is fixed in S8 and recorded).
2. **Pairwise:** Wilcoxon signed-rank test on paired seeds for every controller pair, with Holm
   correction across the pairs and metrics tested. Effect sizes are reported next to p-values.
3. **Ranking stability:** rank the controllers in each condition, then compute Kendall's tau between
   the rankings of every pair of conditions. A Bayesian check (benavoli2017bayes) is optional.
4. **Ledger:** every number that reaches the paper gets a row in
   [`../paper/claims.csv`](../paper/claims.csv): claim, script, output file.

## 11. Calibration and validation (planned, after field data)

Once turning counts exist (protocol in [`../data_collection_protocol/`](../data_collection_protocol/)):

- Compare simulated and observed 15-minute turning volumes with the GEH statistic, a common
  convention in traffic model validation. The acceptance threshold is chosen and stated before the
  comparison.
- Compare simulated cycle and green times with the stopwatch observations.
- Report calibration in its own section, and keep the synthetic-demand results labelled as such.

## 12. Reproducibility

- Pinned inputs with SHA-256: boundary, PBF, network (`053f1dd9...`).
- Configs in `configs/`; seeds listed; SUMO version recorded per run.
- Tests: `pytest` with an external basetemp (see `CLAUDE.md`).
- Every derived file has a provenance label; synthetic data is never presented as observed.

## 13. Threats to validity

| Threat | How it is handled |
|---|---|
| Synthetic demand and assumed vehicle mix | Claims limited to ranking robustness; wide demand range; mix ablation |
| Signals may not operate as tagged, or police override them | Field check; what-if framing if not operating |
| Lane use at corridor signals is assumed | Declared in `kathmandu_net.yaml`; checked on site |
| Lane counts mostly untagged | Corridor lanes checked on site; lane counts used are reported |
| SUMO's lane-based model vs motorcycle filtering in Kathmandu | Stated as a limit; sublane model not adopted yet (a candidate ablation) |
| Results depend on seeds | At least 10 paired seeds, intervals and non-parametric tests |
| Simulator-specific results (libsignal) | Simulator version pinned; scenario files published |
