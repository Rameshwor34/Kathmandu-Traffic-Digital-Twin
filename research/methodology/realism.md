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

## Amendments

1. **2026-12-22, after the R3c runs. R3c is reported as a failed experiment.** The reading rule had no
   validity check, which was an oversight. The runs show gridlock and thousands of collisions at
   demand the baseline clears freely, so the rule's answer is recorded but not used. A new attempt
   needs a repaired junction and a stated validity check first (for example no collisions, and all
   trips finished at 1,500 veh/h).
