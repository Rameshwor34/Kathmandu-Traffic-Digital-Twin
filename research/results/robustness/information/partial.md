# Timing or a ten-percentage-point repair?

[Paired results](partial.csv) · [Supplement, page 6](../../../paper/information.pdf) · [Original grid](surface_32.csv)

The size of the proposed repair changes the answer. On the recorded Kathmandu schedules a ten-point reduction in the target miss rate did better than the timing option in all 36 comparisons starting at 10%, 20% or 30% loss. Starting at 40% or 50%, timing led in 19 of 24 comparisons. Those 24 cells include four repair leads and one tie.

**Matched comparison.** Repeat the selection and scoring on exactly the same two blocks, changing only the repair option to actuation with zero imposed misses. Full restoration led timing in all 60 positive-loss cells on each held-out block. The original 72-cell analysis also included 12 zero-loss cells and scored choices on their training sample. Matching the menus and test schedules removes those two differences. At 10% initial loss, both repairs offer the same action.

| Repair option | Repair led on both blocks | Timing led on both | Tied on both | Opposite signs |
|---|---:|---:|---:|---:|
| Ten points | 39 | 17 | 1 | 3 |
| All imposed misses | 60 | 0 | 0 | 0 |

All three opposite signs occurred at 40% initial loss. They involved low uncertainty at 0% and 20% volume error and medium uncertainty at 20% error. Each block trains the choices used to score the other. Agreement between them supplies a sensitivity check on this sample.

## A worked decision

Under high uncertainty, starting at 40% loss, both training halves preferred nominal timing over impaired actuation. Reducing misses to 30% made actuation worth using, saving 16.37 seconds per scheduled vehicle on the other halves combined. Providing the design demand without an imposed volume perturbation saved 23.42 seconds. At a 30% error magnitude the timing gain fell to 15.02 seconds. Only four error magnitudes were tested. The timing gain actually rises slightly at 10% error. Interpolation would require assumptions about the untested region.

| Held-out delay difference in seconds per vehicle | 0% error | 10% | 20% | 30% |
|---|---:|---:|---:|---:|
| Draws 0–15 scored, 16–31 used for selection | +6.58 | +7.59 | +5.33 | −0.66 |
| Draws 16–31 scored, 0–15 used for selection | +7.52 | +7.28 | +4.27 | −2.04 |
| Both blocks, ten-point repair | +7.05 | +7.44 | +4.80 | −1.35 |
| Both blocks, full repair | −25.88 | −25.50 | −28.13 | −34.28 |

At 50% initial loss under the same uncertainty, a ten-point improvement left actuation worse than nominal timing on both training halves. A zero repair gain means the policy retained nominal timing. It says nothing about the physical efficacy of a detector repair.

## Analysis contract

This is a post hoc comparison on existing simulations. The study had already inspected the full grid. Both original blocks are used for evaluation in turn. Neither is a new prospective sample.

* Within each tier and grid cell, select one action across nine equally weighted cases. Each case has 16 draws per block with two matched replicates per draw. The 576 scores per action give each schedule equal weight. Use the original alternating perturbation signs. No training step sees the evaluation block's costs.
* At initial loss q, the baseline chooses nominal timing N or actuation Aq. The timing menu adds Ws at volume error magnitude s. The two separate repair menus add A(q−10) or A0. Baseline ties prefer N and upgrade ties retain the baseline. Score the selected action even if its held-out gain is negative. No costs of implementation enter the calculation.
* The nominal plan uses nominal movement shares. Each Ws uses shares estimated from a separate synthetic design under the draw's origin–destination pattern and fleet mix. Its advantage over nominal timing can reflect both the volume and the movement shares. Comparing Ws to W0 holds the draw-specific shares fixed. The detector mask compares the same vehicle and seed hash to each target probability. Its realised share can differ from that target.
* The paired difference is the delay of the repair menu's selection minus that of the timing menu's selection. A positive sign favours the timing menu. Neither option has to exercise its upgrade. The difference alone cannot show whether a forecast was used.
* In [partial.csv](partial.csv), fit uses all runs for both selection and evaluation. Held rows train on the other block. Each action triple gives baseline, timing and repair in that order, first scored on block one then on block two. The columns `block1_s` and `block2_s` give the corresponding differences. Columns prefixed with `full_` use full restoration. The timing option stays fixed. The program checks all 100 timing-versus-impaired-actuation means and both fitted option gains against the original grid.
* For a fixed selection on each test schedule let f be the share still travelling or never inserted. Allow independent additional costs up to H seconds per open record. The lowest difference subtracts H times the mean timing selection's f, with f set to zero on shared actions. The upper endpoint adds the corresponding repair amount. Charging each affected open trip the full cap attains each endpoint separately. This holds the fitted choices fixed. It cannot bound the effect of refitting with more complete training data. These are sensitivity ranges, with no estimate of how probable any completion is.
* For the ten-point repair at H = 300 s, 16 timing leads and 34 repair leads survive, leaving ten cells without a strict ordering. At H = 1,200 s the counts are four, 21 and 35. For full restoration, 56 and 48 of its 60 leads survive the respective caps. Adjacent cells share actions, so counts describe this grid only. No cap is empirically calibrated.

## External check

For each RESCO site, compare seeds 601–603 with 604–606, then enumerate all ten distinct equal partitions for the ten-point repair, scoring both directions. Identical timing splits reuse nominal results as in the original analysis. The [simulation script](../../../../scripts/run_resco_information.py) varies the SUMO seed, the vehicle mask and the sign of alternating stage perturbations. Seed parity determines the sign. Each site reuses one fixed hour of trips. Split minima and maxima therefore measure sensitivity to partitioning these six runs. Each site supplies only one demand sample. The script rejects any missing or unfinished trip, so the cap columns are omitted for these completed cohorts.

No split selected forecast timing. In Cologne at 30% initial loss the difference spans −0.086 to +0.352 s across partitions. A positive difference here reflects the cost of adopting a repair on the strength of three seeds. It cannot be attributed to using a forecast. All absolute differences across both sites stayed below 1.1 s. The original stopping decision for a general crossover claim remains in force.

## Reproduction

From the repository or author archive run `python scripts/partial_repair.py` and `python -m pytest -q tests/test_robustness/test_partial_repair.py`. NumPy is required for the analysis and pytest for the tests. The analysis checks the committed CSV by default. Use `--write` only to replace the table.
