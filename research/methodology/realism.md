# R3 model-realism ablations

Written before any R3 run. Exploratory: no hypothesis tests and no retuning. All demand is
synthetic. The question is whether three modelling shortcuts could change the R1 and R2
conclusions, not which model is right for Kathmandu.

## R3a. Queue discharge

An isolated one-lane approach (1 km, 50 km/h limit) with 30 s green in a 90 s cycle and a standing
queue. Vehicle types come from the study's own route files. Each class alone and the assumed mix,
20 usable cycles × 5 seeds (701 to 705), 1 s steps as in every other run. An instantaneous
detector at the stop line gives crossing times.

- **Saturation headway:** mean headway from the fifth queued vehicle on, within green.
- **Start-up lost time:** sum over the first four vehicles of headway minus saturation headway.
  The first headway runs from the start of green.
- **Reference:** about 2 s of start-up lost time, a manual default as quoted by Aharoni (2026).
  It is not a Kathmandu measurement.

## R3b to R3d. Ablations

Nine R2 nominal cases (three patterns × 1,500, 2,000, 2,500 veh/h), seeds 511 to 520, R1
retuned settings, same routes as R1. The baseline is the published R1 confirmation run.

| Condition | Change | Arms | Runs |
|---|---|---|---:|
| R3b start-up | `startupDelay` on every type, set on the R3a approach so the mix loses 2.0 ± 0.25 s. Run only if R3a finds less than 1 s | five | 450 |
| R3c filtering | Sublane model: 0.8 m lateral resolution, SL2015, arbitrary alignment, 0.5 m lateral gap for all types. Values are `published, Chennai` (arXiv:2509.21745), not Kathmandu | five | 450 |
| R3d detection | Max-pressure misses each vehicle for its whole trip with probability 0.10 or 0.20 | max-pressure | 180 |

For R3d the other four arms are the baseline runs. Actuated detectors stay perfect, so R3d can
only make max-pressure look worse relative to actuated control.

**Outcomes** per case: leader, Kendall tau-b against the baseline order on the same seeds, change in
each arm's delay, and actuated minus max-pressure with a 95% interval from 10,000 seed
resamples.

**Reading rule, fixed now.** A condition *changes the picture* if the leader differs in at least
three of nine cases, or if actuated minus max-pressure takes the opposite sign to the baseline
with an interval excluding zero in any 2,500 veh/h case. Otherwise it does not.

## R3e. Simulation step length

Added 2026-12-22 before its runs, after a one-seed probe gave 45.2, 37.9 and 36.0 s of mean delay at
1.0, 0.5 and 0.25 s steps. The question is whether rankings, not absolute delays, depend on the step.

- 0.5 s steps, all five arms, the same nine cases, seeds, routes and settings as R3b to R3d: 450
  runs. Our controllers still decide once per second. SUMO's actuated logic runs at every step.
- **Validity check, first:** no collisions, no signal violations, and every cohort trip finished in the
  1,500 veh/h runs of the actuated, max-pressure and Webster arms, as in the baseline. If it fails, the
  condition is reported as failed and the reading rule is not applied.
- Then the same outcomes and reading rule. Also report tau-b and the size of the delay change per arm.

## R3f and R3g. Lane widths and a second attempt at filtering

Added 2026-12-22 before their runs, after a diagnosis of the R3c gridlock on seed 511 (balanced,
1,500 veh/h, actuated).

**Cause found.** The first vehicle to stop is a 2.5 m bus at the end of a 2.25 m turning lane, with
nothing ahead of it. Making only buses and trucks 2.2 m wide cut mean delay from 1,212 to 49 s.
Removing any single Durbar Marg turning movement did not help. So the cause is vehicles wider than their lane,
not the junction's merged geometry. The narrow lanes come from OpenStreetMap: `28579337` is tagged
`width=9`, `lanes=4`. Others are wide (`224839048`: `width=14`, `lanes=2`), and vehicles queueing side
by side there then meet at a single turning lane. The conversion follows the tags; the tags are the problem.

**Lane-width copy.** `scripts/build_width_copy.py` sets every tagged lane width to between 3.0 and 3.5 m
in a separate copy. 3.0 m is the 2.5 m bus plus the 0.5 m lateral gap. This is a modelling assumption, not
a survey, and it removes side-by-side car queues that may exist on wide roads. The published network,
its hash and all earlier results stay as they are. Turning paths are redrawn, so 559 of their lanes get a
new speed limit; [the record](../results/robustness/r3/width_copy.json) lists what may and may not change.

**Setting, chosen on development seeds.** 0.8 m resolution, SL2015 and 0.5 m lateral gap throughout.
Three alignments from most to least free: `all_free` (as R3c), `motorcycles_free` (other types keep to
the lane centre), `all_centred`. Seeds 501 to 506, three patterns at 1,500 veh/h, three arms: 54 runs
each. The first in that order that passes the validity check is used. If none passes, R3f is reported as failed.

| Condition | Change | Compared with | Runs |
|---|---|---|---:|
| R3g widths | Lane-width copy, lane-based model, R1 settings and routes | R1 baseline | 450 |
| R3f filtering | Same copy, chosen lane-sharing setting | R3g | 450 |

**Validity check, first:** as in R3e. Then the outcomes and reading rule above. Seed 511 was used in the
diagnosis with one arm, so results are also reported without it. Webster timings and expected flows are not recomputed, because movements and demand are unchanged.

## R3h. Missed vehicles for actuated control too

Added 2026-12-22 before its runs. R3d blinded only max-pressure, so it favoured actuated control by
design. Here both controllers miss the **same vehicles**.

- A missed vehicle gets a copy of its type that SUMO's actuated detectors do not track (`vTypes`). Its
  driving is unchanged. Vehicles are picked by the R3d hash, for the whole trip.
- Mechanism check on development seed 501 (balanced, 1,500 veh/h): 0% missed gives exactly the
  unmodified result (44.549 s). 10%, 20%, 50% and 100% give 50.5, 51.2, 56.7 and 434.5 s.
- New runs: actuated at 10%, 20% and 40%, and max-pressure at 40%, nine cases, seeds 511 to 520, R1
  settings: 360 runs. Max-pressure at 10% and 20% comes from R3d.
- **Main comparison:** both controllers blinded, at 10% and 20%, with the outcomes and reading rule above.
  40% is a stress case, reported but not used for the conclusion. Actuated-only results are also reported.
- No validity check applies, because the traffic model is unchanged and unfinished trips are a possible
  effect of missed vehicles. Collisions and signal violations are still reported.
- Misses are independent and random. Real detectors fail in clusters, by lane or by site, which this does not cover.

## R3i. Regret when both controllers miss vehicles

Added 2026-12-22 before its runs. R3h used nominal demand only, so it could not say whether actuated
control is still the low-regret choice under uncertain demand.

- Every R2 draw and seed (3 tiers x 9 cases x 32 draws x 2 seeds), actuated and max-pressure, with 10% and
  20% of vehicles missed as in R3h: 6,912 runs. Routes, settings and the other three arms are those of R2.
- Regret is computed per draw against the lowest of the same five arms, as in R2.
- **Decision rule.** At a given rate, actuated control stays the low-regret choice if its largest mean
  regret over the nine cases is the smallest of the five arms in **all three** tiers. Otherwise the paper's claim
  is limited to better detection than that rate.
- Also reported: the largest mean regret per arm, cases where each arm has the lowest mean regret, and
  actuated minus max-pressure regret with a 95% interval from 10,000 draw resamples (seed 704).
- Settings are not retuned for missed vehicles, and misses are independent, as in R3h.
- One run per controller was made to test the script (medium tier, first draw, 20%) before this was written.

## R3j. Lane counts that match measured discharge

Added 2026-12-22 before its runs, after the [capacity check](../evidence/README.md#capacity-check). Modelled
junction capacity was 0.49 to 1.53 times what Kathmandu measurements imply for the tagged widths.

- **Lane-count copy.** `scripts/build_capacity_copy.py` gives each road with a tagged width W round(W x 523.6 / 1,805)
  lanes, at least one, of equal width. 96 of 813 roads change. Roads, movements, permissions, speeds and
  signal stages stay as published. Approach capacity then lies between 0.77 and 1.25 of the measured relation.
- **Control.** The same rebuild without lane changes gave exactly the published network's delays in 8 probe
  runs (seed 501, four controllers, two volumes).
- Known before writing this: on seed 501 the copy is much more congested (actuated 44.5 to 69.1 s at 1,500 veh/h and
  65.8 to 445.2 s at 2,500, balanced). Settings tuned on the old network may therefore be unfair.
- **Retuning.** 54 settings from the range R1 ended with, three patterns at 1,500 and 2,500 veh/h, seeds 501 to
  506: 1,944 runs. Lowest mean delay per family, as in R1. No range extension. Settings on an edge are reported.
- **Main result.** The nine cases, five controllers, seeds 511 to 520, retuned settings: 450 runs against the R1 baseline,
  with the outcomes and reading rule above.
- **Secondary.** The same 450 runs with the R1 settings.
- No unfinished-trip check applies, because congestion is the expected effect. Collisions and signal violations
  must be zero.
- Webster still plans with the expected flows of the published network, since demand and routes are unchanged.

A road of 4.5 m becomes one lane, so a waiting right-turner blocks everyone behind. Real drivers would filter past. The
copy is therefore pessimistic where the published network is optimistic, and neither is a calibrated model.

## R3k. The same lane counts with turns kept apart

Added 2026-12-22 before its runs, because R3j failed its collision bar and the cause was found in how the copy was built.

- **Cause.** Seven R3j runs with the R1 settings were replayed and each vehicle followed. All their collisions
  are at Keshar Mahal, on the 80 m road that went from one lane to two. (a) The copy let both new lanes turn
  left, so vehicles swapped lanes at the stop line into the car beside them. (b) A one-lane right turn fanned out
  over both new lanes and cut across through traffic. The published network has no such crossing. The R3j copy has 83 pairs of
  crossing movements on one approach.
- **Repair.** `scripts/build_capacity_copy.py --apart` uses the same lane counts. On a road that gains lanes, left turns
  leave from the kerb lane and right turns and U-turns from the inner lane. A one-lane turn into such a road enters on
  its own side. The copy then has no crossing pair. All R3j structure checks still apply, and the R3j copy rebuilds unchanged.
- **Retuning.** As in R3j: 54 settings, three patterns, 1,500 and 2,500 veh/h, seeds 501 to 506, 1,944 runs.
- **Gate.** The five chosen settings must have no collision on those development runs (180 runs). If one does, R3k stops
  there and is reported as failed.
- **Main result.** The nine cases, five controllers, seeds 511 to 520, retuned settings: 450 runs against the R1 baseline,
  with the outcomes and reading rule above. These seeds were already used for R3j, so the direction of the result is
  partly known. They are kept because the comparison with R1 is paired.
- **Bar.** Collisions and signal violations must be zero in all 450 runs, as in R3j. No affected seed is dropped. If the bar
  fails again there is no third repair without surveyed lanes.
- Turning lanes of their own are an assumption. No lane marking was observed.

## R3l. Wider ranges and uncertain demand on the repaired copy

Added 2026-12-23 before its runs. R3k left two questions: three settings sat on the edge of their range, and the regret result of
R2 was only ever tested on the mapped lanes.

**Part 1, wider ranges.** 22 new settings on the R3k development runs (three patterns, 1,500 and 2,500 veh/h, seeds 501 to 506,
792 runs): fixed cycles of 200 and 240 s, Webster at 1,800 to 2,200 veh/h with cycle caps of 60, 75 and 90 s, actuated with
greens of 90 to 300 s and gaps of 5, 6 and 8 s. The best of old and new settings per family is used. There is one widening. An
edge that remains is reported. The nine cases then run again (450 runs, seeds 511 to 520) with the R3k bar and reading rule. If the R3k
verdict does not repeat, the paper reports both and draws no conclusion about lane counts.

**Part 2, regret.** Every R2 draw and seed (3 tiers x 9 cases x 32 draws x 2 seeds) with five arms and the part 1 settings:
8,640 runs. Webster plans on the nominal case. Regret is computed per draw against the best of the five arms, as in R2.

- **Decision rule**, the same as in R3i: actuated control stays the low-regret choice if its largest mean regret over the nine
  cases is the smallest of the five arms in **all three** tiers. Otherwise the paper limits that claim to the mapped lanes.
- **Validity.** No signal violation, and at most 0.1% of runs with a collision. With 8,640 runs a bar of zero would fail on a
  single event that cannot move a mean over 64 runs by much. No run is dropped.
- Also reported: the arm with the lowest mean regret per case beside R2, and actuated minus max-pressure with a 95% interval
  from 10,000 draw resamples (seed 704).
- R3k makes the direction partly predictable: max-pressure led two of three nominal cases at 2,500 veh/h.
- Many trips will not finish at high demand, so delays and regrets there are lower bounds.

## R3m. Lanes read from satellite imagery

Added 2026-12-23 before any run on this network, while R3l part 1 was running and unread. Esri World Imagery (Vantor GeoEye-1,
captured 15 December 2025, 0.46 m native) shows stop lines and lane lines at some approaches.
[Readings](../evidence/corridor_lanes_imagery.csv): four of 14 stop lines have a readable lane count, three more only a width, and seven are hidden.

- Durbar Marg northbound has **two** marked lanes in about 10 m. The map has four in 9 m.
- The road between Keshar Mahal and Durbar Marg has two lanes each way of about 3.5 m. The map's count is right and its width is wrong. The R3j
  and R3k copies cut this road to one lane, which is **wrong**.
- **Network.** [30 roads](../evidence/imagery_network.csv) are set from these readings, each marked as seen or assumed. 26 change their lane
  count. Every other road keeps the published lanes. Turns keep to their own side, as in R3k. Same structure checks.
- **Settings.** All 76 settings of R3k and R3l, three patterns, 1,500 and 2,500 veh/h, seeds 501 to 506: 2,736 runs.
  Gate as in R3k. Edges are reported, with no further widening.
- **Main result.** Nine cases, five controllers, seeds 511 to 520, 450 runs against the R1 baseline. The bar and reading rule are those of R3k.
- **Regret.** The study planned as R3l part 2 runs on this network, with its decision rule, validity bar and outputs unchanged.
- One reader (an AI assistant) read the images once. Widths are good to about 1 m. Shadow, tree cover and unmarked roads
  limit it. This is better evidence than a map tag and weaker than a site visit. It is not a calibration.

## Amendments

1. **2026-12-22, after the R3c runs. R3c is reported as a failed experiment.** The reading rule had no
   validity check, which was an oversight. The runs show gridlock and thousands of collisions at
   demand the baseline clears freely, so the rule's answer is recorded but not used. A new attempt
   needs a repaired junction and a stated validity check first (for example no collisions, and all
   trips finished at 1,500 veh/h).
2. **2026-12-22, after the development runs. R3f is reported as failed.** All three settings had collisions,
   so none was chosen and its confirmation runs were not started. The zero-collision bar was kept.
3. **2026-12-22, after R3i.** The rule passes at 10% and fails at 20%, so the paper's claim is limited to
   about 10% missed. At 20% the medium tier fails by 0.4 s, which is within noise. The low tier fails by 10.4 s.
4. **2026-12-22, after the R3j runs. R3j failed its collision bar.** 8 of the 450 main runs had a collision, so
   the reading rule is not applied. The numbers are reported as description. Dropping the affected seeds for every
   arm was decided after seeing the results and is labelled as such.
5. **2026-12-23, after R3k. R3k passed its gate and its bar, and the reading rule says it changes the picture.**
   Fixed time, Webster and actuated settings sit on an edge of the range tried, which was not extended, as stated above.
   R3j and R3k disagree on five leaders. That comparison was not planned and is described only.
6. **2026-12-23, before any R3l part 2 run and before reading part 1. The regret study moves to the R3m network.** The imagery shows that
   the R3k copy is wrong on the road between the two main junctions, so 8,640 runs on it would test a layout known not to exist.
   Part 1 finishes as planned, because it answers whether R3k depended on the setting ranges.
