# Same routes, opposite volume errors

**Lowering the timing input by 30% incurred 14.92 more seconds of delay per scheduled vehicle than raising it by 30%.** The median difference was 10.08 s. The lower input cost more on 149 schedules and less on 67. Both halves gave a positive mean difference, 15.43 and 14.40 s respectively. These are descriptive results for the 216 selected schedules.

| Paired difference, first minus second | Mean (s) | First lower / higher / tied | H = 300 s | H = 1,200 s |
|---|---:|---:|---:|---:|
| Lower input minus higher input | +14.92 | 67 / 149 / 0 | +12.06 to +17.81 | +3.47 to +26.49 |
| Lower input minus W0 | +12.20 | 60 / 156 / 0 | +9.05 to +15.09 | −0.40 to +23.77 |
| Higher input minus W0 | −2.72 | 118 / 92 / 6 | −5.00 to −0.73 | −11.83 to +5.23 |

Each open trip can accrue between zero and H additional seconds. For the lower endpoint, add H only to the second arm's open trips, then reverse for the upper endpoint. Identical programmed greens at all four signals imply shared costs. Six higher-input comparisons kept W0's entire program and matched every recorded study metric. These are bounds on a fixed sample. The caps have no empirical calibration. At H = 1,200 s either comparison with W0 can reverse even though the direct comparison retains its sign.

Both perturbations reduced accrued delay relative to W0 on 33 schedules and increased it on 68. A lower input was worse and a higher input better on 85, with the converse on 24. In the six remaining cases the higher input tied W0 and the lower input helped three and hurt three.

| Group | Lower minus higher mean (s) | Lower minus higher median (s) | Lower input won |
|---|---:|---:|---:|
| Low uncertainty | +12.84 | +9.92 | 23 / 72 |
| Medium uncertainty | +15.15 | +13.51 | 19 / 72 |
| High uncertainty | +16.76 | +7.27 | 25 / 72 |
| Balanced | +16.99 | +12.97 | 16 / 72 |
| North–south | +1.93 | −1.27 | 43 / 72 |
| Centre-bound | +25.82 | +20.86 | 8 / 72 |

The mean and the majority disagree in north–south traffic. Its 300 s bounds include zero. The high-uncertainty and 2,500 veh/h subsets also admit a reversal at H = 1,200 s. Each grouping reuses the same simulations.

| Cohort and diagnostic counts | Lower input | W0 | Higher input |
|---|---:|---:|---:|
| Scheduled | 219,395 | 219,395 | 219,395 |
| Still driving | 2,128 | 2,307 | 2,101 |
| Never entered | 1,470 | 1,574 | 1,484 |
| Teleport starts during measurement | 34 | 61 | 34 |

No measurement-window collision involvement, monitored signal violation or short all-red period was recorded. Teleports change traffic dynamics. These checks provide no field safety assurance.

## What this comparison identifies

[Design](signed_plan.md) · [Pilot decision](signed_sample.md) · [Original-sign replays](signed_replay.csv) · [Opposite signs](signed_runs.csv) · [Paired summaries](signed_summary.csv)

This follow-up is exploratory. The [original timing analysis](timing.md) compared downward and upward 30% perturbations on different schedules. Here each schedule has three outcomes with exactly the same routes, seed, origin–destination design, class mix, and signal settings. W0 uses the draw's expected volume. The two other arms use 70% or 130% of that volume at every movement. Only one arm was newly simulated per schedule. All 18 original-sign replays matched every published field. A separate XML check verified route hashes, scheduled counts and mean delays for the 18 replays and 216 missing-sign runs.

The pilot followed [the sampling rule](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/commit/6866c9e). The [sample choice](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/commit/414727b) retained draws 0, 1, 16 and 17 of every tier and case, with both replicates. Draws 0 and 1 form the first block and 16 and 17 the second. Each tier contributes 72 schedules. The schedules share underlying random inputs across tiers. This subset has no claim to full Latin hypercube coverage.

The delay is the mean of departure delay plus time loss for vehicles scheduled in [600, 2400) s. Include elapsed delay for unfinished trips and waiting through 3,600 s for vehicles that never entered. SUMO 1.29.0 ran with a 300 s waiting timeout and one-second steps. Results describe accrued costs on one synthetic demand model. The results cannot tell an operator to bias a forecast or predict a benefit in local service.

## Reproduction

Run `python scripts/review_signed_volume.py` and `python -m pytest -q tests/test_robustness/test_signed_volume.py` from the repository or review archive. The analysis checks the fixed sample, all pilot fields, sign assignment, pairing against W0 and the original perturbation, and consistency with the reconstructed timing vectors. The digest in [timing.csv](timing.csv) binds each pair of route hashes to its seeds.

For a complete rerun use a separate checkout prepared with the original R1 and R2 caches, environment and SUMO 1.29.0. Run `python scripts/run_signed_volume.py --pilot` then `python scripts/run_signed_volume.py`. The published sample remains fixed for reproduction, regardless of machine speed. The pilot requires a fresh pilot cache. Interruption of the second command permits reuse of matched completed jobs. Run `python scripts/review_signed_volume.py --raw` for local XML verification, including independent cohort and mean checks. Only `--write` on the review script replaces the reference summary.
