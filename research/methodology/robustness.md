# Robustness extension: R1 retuning and R2 uncertain demand

**Status: preregistration.** Written before any R1 or R2 run. The commit that adds
this file, once public, is the reference version. Later changes go in the amendment
log at the end, with the reason and whether results had been seen.

All demand is synthetic. Results describe the model `narayanhiti_north`, not traffic
in Kathmandu. No calibration or field validity is claimed.

## Why S8 needs this

Checked against the repository on 2026-12-22:

| Weakness | Evidence |
|---|---|
| Four of the five S8 settings sit on the edge of their tuned range | `s8_tuning.yaml` and `s8_sweep.yaml`: fixed 70 s, coordinated 70 s and Webster 1,600 veh/h/lane are the lowest tried. Max-pressure 20 s is the highest. Only actuated (gap 3 s) is interior |
| Actuated maximum green was never tuned | `max_green_s` is 60 in every S8 config. Aharoni (2026) shows this setting can reverse a comparison with fixed time |
| The demand grid is a set of 15 scenarios, not a distribution | It cannot say how likely a change of leader is |
| Webster always receives the expected flows of the pattern it is tested on | S8 does not measure the cost of planning on wrong counts |

Prior work is summarised in
[excluded.md](../literature_review/excluded.md#recent-closest-work-2025-2026-cited-but-not-counted).

## Common rules

- Subnetwork SHA-256 `4a08722f950a2f71a0f6aedc3f8de4260957cc717b03e6acf0607917973176bd`
  and SUMO 1.29.0. Abort on a mismatch.
- Harness: `src/traffic_twin/experiments/` unchanged, code hash
  `a35ee00f47b5f4fec818291aa7ff3ec9577314d3134e607d3291af6e9b668839`. This is the S9
  hash. S8 recorded `ca2e34ad...`, and S9 changed only the warning log. On 2026-12-22
  the current harness reproduced 20 of 20 S8 runs exactly on Linux (seed 201, five
  controllers, balanced and to_centre, 1,500 and 3,000 veh/h).
- S8 timeline: 600 s warm-up, 1,800 s measured, 1,200 s drain, teleport after 300 s.
  Yellow 3 s, all-red 2 s, minimum green 6 s.
- Outcome: mean delay per run as defined in S6, including unfinished and
  never-inserted vehicles.
- Every run is kept. Report unfinished and never-inserted trips, teleports,
  collisions, load growth and signal violations. A cell is *growing* if any seed has
  load growth above 1.25. Delays there are horizon-dependent lower bounds.
- Failed executions are repeated with the same inputs. Never substitute a seed.
- Routes are byte-identical for all controllers within a (demand, seed), checked by hash.
- Fingerprint each run on network, code, config, draw, seed and SUMO version.
- New code lives in `src/traffic_twin/robustness/`. S8 and S9 files stay frozen.
- Seeds used before and excluded: 42-44, 101-105, 201-212, 301-304, 401-412.

## R1. Does the ranking survive retuning?

**Question.** Is the S8 order a property of the controller families, or of the
settings we picked?

### Grids

| Family | Settings | Count |
|---|---|---:|
| Fixed | common cycle 44, 60, 70, 80, 90, 110, 130 s | 7 |
| Coordinated | same cycles, S8 offsets | 7 |
| Webster | saturation flow 1,200 to 2,000 by 200 veh/h/lane × maximum cycle 90, 120, 150 s | 15 |
| Actuated | maximum green 15, 20, 30, 45, 60, 90 s × gap 2, 3, 4 s | 18 |
| Max-pressure | decision interval 5, 10, 15, 20, 30, 40 s | 6 |

The shortest cycle is 44 s because Durbar Marg and Sama Marg have four stages, each
needing 6 s of green and 5 s of clearance. Keshar Mahal has three stages and
Narayanhiti two. At 44 s the four-stage junctions have no spare green. All other
parameters stay at their S8 values.

**Extension.** If a selected global value is the first or last on an axis, extend that
axis by one step on the same development runs and select again, at most twice:

| Axis | Lower steps | Upper steps |
|---|---|---|
| Cycle | none, 44 s is the physical limit | 150, 170 s |
| Saturation flow | 1,000, 800 | 2,200, 2,400 |
| Maximum cycle | 75, 60 s | 180, 210 s |
| Maximum green | 10, 8 s | 120, 180 s |
| Gap | 1 s, then the 1 s step length is the limit | 5, 6 s |
| Decision interval | 3, 1 s (the limit) | 60, 90 s |

A value at a physical limit is accepted and reported as such. If two extensions still
leave the best value on an edge, stop and report to the owner before confirmation. If
the outer values give identical delays because the limit never binds, record the axis
as flat and keep the first value in table order.

### Development

Three patterns × 1,500, 2,500 and 3,000 veh/h × seeds 501-506: 53 settings × 54 =
2,862 runs before extensions.

- **Retuned-global:** the setting with the lowest unweighted mean of run mean delays
  over all 54 runs. This is the S8 rule, with ties to the first in table order (the
  first-named axis varies slowest). It gives congested cells most of the weight.
- **Per-cell:** the best setting in each of the nine development cells. This is an
  optimistic reference, since no operator knows the cell in advance. Edge values are
  flagged, not extended.

### Confirmation

Seeds 511-530, all three patterns. No selection on these seeds.

| Rule | Levels (veh/h) | Runs |
|---|---|---:|
| S8-frozen | 1,000 to 3,000 by 500 | 1,500 |
| Retuned-global | 1,000 to 3,000 by 500 | 1,500 |
| Per-cell | 1,500, 2,500, 3,000 only | 900 |

Per-cell settings do not exist at 1,000 and 2,000 veh/h, because those levels are not
developed. Settings shared between rules are simulated once, so 3,900 is an upper bound.

### Analysis

**Primary tests.** Actuated against max-pressure, mean delay, retuned-global settings,
at 2,500 and 3,000 veh/h in each pattern. Six two-sided exact signed-rank tests on 20
paired seeds, Holm across the six, alpha 0.05. Report mean paired differences with
95% percentile intervals from 10,000 whole-seed bootstrap resamples.

- H1a: a test is rejected and the mean difference has the sign seen in S8: the
  ordering survives retuning in that cell.
- H1b: a test is rejected with the opposite sign: the S8 order depended on settings.
- Otherwise the cell is unresolved. That is not evidence of equality.

**Secondary, descriptive.**

1. Response curves per family, with range edges marked.
2. Sign-reversal map. For each controller pair and development cell, over all pairs of
   settings from the initial grids, the share in which the first family has lower mean
   delay. The reversal share is the smaller of that share and its complement. It
   describes the chosen grid and is not a probability.
3. Leader in each condition and Kendall tau-b between conditions, under each rule.
4. Gain from retuning (S8-frozen minus retuned-global) beside the gap between families.

## R2. Does the ranking survive uncertain demand?

**Question.** If planners know demand only approximately, how often is the chosen
controller wrong, and at what cost?

### Demand draws (every prior is ASSUMED)

Nine nominal cases: three patterns × 1,500, 2,000 and 2,500 veh/h. Around each, 32 joint
draws of total volume, side-to-side O-D shares and class mix.

| Quantity | Distribution | Low | Medium | High |
|---|---|---:|---:|---:|
| Total volume | lognormal, mean 1 | CV 0.10 | CV 0.20 | CV 0.30 |
| O-D shares (12 side pairs) | Dirichlet centred on nominal | 224 | 55.25 | 24 |
| Class mix (5 classes) | Dirichlet centred on `DEFAULT_MIX` | 899 | 224 | 99 |

**Concentrations.** A Dirichlet share with mean p has relative standard deviation
sqrt((1 − p) / (p (a + 1))), where a is the concentration. We fix it at a reference
share of 0.10, so a = 9 / r² − 1. For class mix, r equals the volume CV. For O-D shares,
r is twice the volume CV, because totals can be counted at the gateways while O-D
movements must be inferred. The factor of two is a judgement, not a measurement.

- **Sampling.** Latin hypercube over 18 coordinates (1 volume, 12 O-D, 5 mix) from a
  fixed seed, 602, made of two blocks of 16 so that each half is itself a Latin
  hypercube. The three tiers use the same uniforms, so they differ only in spread.
  Dirichlet draws come from gamma quantiles.
- **O-D shares** become multipliers: drawn share over nominal share for that side pair,
  times the pattern's own multiplier. The nominal shares are the same for every vehicle
  class on this network, so one multiplier per side pair is exact.
- **Simulation seeds.** Two per draw, never shared between draws. With cases numbered
  0-8 and draws 0-31, seeds are 601 + 64 × case + 2 × draw + {0, 1}, which spans
  601-1176. Tiers reuse the seeds.

### Arms

Settings are retuned-global from R1.

| Arm | What it knows |
|---|---|
| Fixed, coordinated | nothing about the draw |
| Webster nominal | expected flows of the nominal case |
| Webster informed | expected flows of the realised draw, including its mix |
| Actuated, max-pressure | sensed traffic, detection assumed perfect |

`expected_movement_flow` cannot take a class mix, so the informed arm uses a new
function in the robustness package with the same design-sample rule. A test must show
that it equals the frozen function at the nominal mix, and that the nominal arm never
receives realised flows.

One tier is 9 cases × 32 draws × 2 seeds × 6 arms = 3,456 runs. Run and report the
medium tier first. The low and high tiers are part of this design and are run whatever
medium shows, once the owner has accepted the measured time.

### Outcomes

A draw's delay for an arm is the mean over its two seeds. A planner cannot hold both
versions of Webster, so the **primary choice set** has five arms with Webster nominal.
The second set swaps in Webster informed. Report both.

1. Probability that each arm has the lowest delay. Exact ties are split equally.
2. Pairwise win probability.
3. Mean and 90th-percentile regret in seconds, against the best arm for that draw. The
   minimum over noisy means is biased low, which inflates regret. Also report regret
   with the best arm chosen on one seed and scored on the other, averaged both ways.
4. Kendall tau-b between each draw's order and the order at the nominal case. The
   nominal order comes from R1 confirmation: retuned-global, same pattern and level.
5. Cost of misinformation: Webster nominal minus Webster informed.
6. Variance split between demand draws and simulation seeds, from the nested design,
   for each arm and for each pairwise difference.
7. Regret against distance from nominal: Jensen-Shannon divergence (base 2) between
   side-pair shares, and separately the volume ratio. 1 − SSIM is secondary, because it
   depends on how the matrix is ordered.

**Resampling.** Demand draws are the independent units. Intervals use 10,000 bootstrap
resamples of whole draws within a case, keeping both seeds. Runs are never treated as
independent.

**Decision rule.** In a case and tier, the leader is the arm most often best in the
primary set. Call it *robust* only if the lower end of the two-sided 95% Wilson interval
for its probability of being best, with n = 32, is at least 0.80. In practice it must be
best in at least 31 of 32 draws. Otherwise report "not robust" and the regret of choosing
it. We use Wilson because a bootstrap interval collapses to a point when one arm wins
every draw.

**Stability.** Repeat outcomes 1 and 3 on each half of the draws. If a leader or a robust
label differs between halves, say so and do not generalise from that case.

## Compute and storage

The 20-run check above took 48 s with four processes on the owner's computer, in a Linux
VM: about 2.4 s per run. That mix has no short max-pressure intervals, which are slower.
At that rate R1 development takes about 1.9 h, R1 confirmation up to 2.6 h and one R2 tier
2.3 h. Time a 20-run pilot for each study and print the projection first. Above 4 h, ask
the owner.

One uncompressed `tripinfo.xml` averages 0.86 MB, so 10,000 runs would need about 9 GB,
and C: had 8.6 GB free on 2026-12-22. Store trip files gzipped (one sample shrank to
131 kB), and check free space before each batch.

## Known limits

- The generator has no entry from the west, and the largest balanced side pair (26.5%) is
  south to south. Both come from the subnetwork cut and assumed gateway weights. Draws
  around these patterns inherit them.
- Draws vary demand only. Lane use, saturation behaviour, detection and lane-based
  motorcycles stay fixed. R3 covers some of these if approved.
- SUMO start-up lost time has not been measured. If it is near zero, as Aharoni found in
  another simulator, short greens are favoured. Interpret R1 only after the R3 discharge
  check, or state this limit beside the result.

## Amendments

1. **2026-12-22, before any R1 or R2 run. In-process execution.** Runs use libsumo inside
   the worker instead of a TraCI socket, through `traffic_twin.robustness.backend`.
   Controllers, demand, metrics code and signal checks still come from the frozen harness.
   The runner repeated 75 published S8 runs (five controllers, three patterns, five levels,
   seed 201) and matched all 15 compared fields in every run, route hashes included
   ([record](../results/robustness/r1/equivalence.json)). The scripts refuse to run
   if the runner code changes without a new check. Reason: speed. No result was known.
2. **2026-12-22, after R1 development and before any confirmation run. Two settings stay on
   a range edge.** After two extensions the selected fixed-time cycle (170 s) and actuated
   maximum green (180 s) were still the largest tried, which triggered the stop rule. The
   owner had delegated such decisions, and this one was taken with the development results
   known. Both settings are kept exactly as selected, without more tuning. The last step
   improved the development mean from 504.5 to 502.1 s (fixed, 0.5%) and from 106.0 to
   104.6 s (actuated, 1.3%). Further extension would favour cycles above three minutes,
   which we judge impractical (ASSUMED, no local guidance checked).
   - `plateau.csv` records development delay at 200 and 240 s cycles, and at 240 and 300 s
     maximum green with gap 5 s. No setting is selected from it.
   - If longer values are better there, both families are under-tuned in R1, and their
     confirmed delay is an upper bound for the family. Any claim that max-pressure beats
     actuated must then say so.
   - The primary tests, seeds, rules and alpha are unchanged.
