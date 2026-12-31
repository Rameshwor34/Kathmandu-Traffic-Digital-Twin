# When does a new input change the signal plan?

[Programmed greens and paired costs](timing.csv) · [Original timing grid](surface_32.csv) · [Partial repair](partial.md)

On the synthetic Kathmandu corridor, changing the volume input altered at least one programmed green in **5,103 of 5,184** comparisons. All 81 unchanged plans reproduced the same reported mean delay. The size and direction of the delay change varied substantially by forecast sign.

[Long et al.](https://arxiv.org/abs/2610.06992) examine whether new information can reach the controller and change an effective action. Here the action is a fixed vector of whole-second green durations chosen before the run. This post hoc audit reuses the original schedules. It tests a different question from predicting individual arrivals online.

## Separate the information supplied to the plan

The nominal plan N uses nominal movement shares and volume. W0 uses shares estimated from a separate ten-hour synthetic design for each draw's trip pattern and fleet mix, scaled to its expected volume. The 11.76 s/vehicle mean advantage of W0 over N bundles those changes. No run changed only the movement shares at fixed nominal volume.

Ws retains W0's movement shares and perturbs only the volume used for timing. Each comparison below subtracts W0 delay on the same routes and seed. Positive numbers indicate that perturbation increased accrued delay per scheduled vehicle. Each magnitude covers 1,728 schedules. A negative sign means a lower input rate and a positive sign means a higher one.

| Absolute perturbation | Lower input, 864 pairs | Higher input, 864 pairs | Both signs | Unchanged programs |
|---|---:|---:|---:|---:|
| 10% | +0.54 | −0.16 | +0.19 | 34 |
| 20% | +5.28 | −0.87 | +2.20 | 25 |
| 30% | +15.82 | −1.73 | +7.05 | 22 |

Only one sign was simulated per schedule. Lower inputs went to even values of draw plus replicate, higher inputs to odd values. The signs use different replicates within a draw, so their difference cannot identify how a single schedule would respond to both signs. An upward bias cannot be recommended from this design.

| Paired delay change in seconds per vehicle | 10% | 20% | 30% |
|---|---:|---:|---:|
| Low demand uncertainty | +0.005 | +1.70 | +5.97 |
| Medium | +0.95 | +2.66 | +6.77 |
| High | −0.38 | +2.25 | +8.40 |
| Balanced traffic | −0.45 | +1.74 | +7.77 |
| North–south | +0.32 | +0.57 | +1.00 |
| To centre | +0.70 | +4.29 | +12.36 |
| Draws 0–15 | −0.004 | +1.94 | +7.17 |
| Draws 16–31 | +0.39 | +2.46 | +6.92 |

These are overlapping summaries of the same experiment. Each schedule receives equal weight, including when a plan stays unchanged. At 30% error, delay fell on 743 schedules and rose on 963. Incomplete trips, teleportation and the one-hour accounting rule can affect the contrasts. No confidence interval or field effect is implied.

## What is it worth to know the detector miss probability?

[Jia et al.](https://doi.org/10.1016/j.trb.2025.103161) study traffic signals under partial connected-vehicle observations. Here a report reveals the **imposed miss probability q** before choosing between actuation and a timed plan. It supplies no additional vehicle detections. The comparison measures the value of knowing which regime applies. Physical repair is a [separate intervention](partial.md).

For each tier, choose one family across nine cases on a block of 16 draws per case. Without a report, minimise mean recorded delay across equally weighted q values. With a report, minimise separately for each q. Keep timing on ties. Score both choices on the other block, then reverse and average the two savings. The metric is delay without the report minus delay with it, in seconds per scheduled vehicle. Each route schedule contributes one mean across the q values. The nested masks reuse vehicle–seed assignments and stay together across the split.

| Equal prior on target miss rates | Timed alternative | Low | Medium | High |
|---|---|---:|---:|---:|
| 0, 10, 20, 30, 40, 50% | N | 10.88 | 17.06 | 14.06 |
| 0, 10, 20, 30, 40, 50% | W0 | 9.41 | 10.69 | 10.36 |
| 0, 10, 20% | Either menu | 0.00 | 0.00 | 0.00 |

For the broad prior with N, both training halves chose actuation through 30% loss and nominal timing above it when q was known. With no label, both halves preferred nominal timing in the low tier and actuation in the high tier. In the medium tier the halves disagreed. Under the narrow prior both decisions always selected actuation. These assumed priors are uncalibrated. The estimates say little about a noisy survey or the cost of measuring reliability.

## Reproduce the audit

Run `python scripts/review_timing.py` and `python -m pytest -q tests/test_robustness/test_review_timing.py` with Python 3.11+, NumPy and pytest. The offline analysis checks pairing, signs, program feasibility and differences against published run means. It takes the reconstructed greens in [timing.csv](timing.csv) as input. Each row covers a draw with two replicates. Bars separate signals 313286659, durbar_marg, 31151322 and 296319783, and slashes separate consecutive stage durations. The nominal contrast averages both replicates. Each signed forecast contrast uses its assigned replicate. The digest identifies the pairing of seeds to route hashes.

In a full checkout with SUMO 1.29.0, the pinned subnet, R1 design shares and the R2 preparation cache, run `python scripts/review_timing.py --rebuild` to reconstruct and compare the table. Only `--write` replaces it. The reconstruction reads the live network's controlled links and applies the study's Webster code with 1,200 vehicles/hour/lane, a 0.5 permitted factor, 6 s minimum green, 5 s clearance and 90 s maximum cycle. It checks the design volumes and route identities. The durations describe the programmed decisions. Archived phase traces were unavailable for a separate check of every displayed signal.
