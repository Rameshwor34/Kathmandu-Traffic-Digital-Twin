# Matched volume-sign extension

This exploratory study follows inspection of the original one-sign-per-schedule grid. The choices below are fixed before generating new outcomes. The earlier paired contrasts use different schedules for positive and negative errors. This extension asks how the same schedule responds to both.

## Sampling and replay

* Measure throughput on 18 original-sign replays covering all nine medium-tier cases, draw 0, both replicates. Include only replay execution and worker startup in the elapsed time. Run no more than eight workers. Extrapolate the time of the full extension by multiplying elapsed seconds by 1,728/18. The sample is a planning estimate only.
* If the estimate exceeds 900 seconds or the full design is infeasible, use draws 0, 1, 16 and 17 in all nine cases and all three tiers. Keep both replicates. This fixes 216 schedules and preserves the first two draws of each original block. Otherwise use all 1,728. The smaller subset does not preserve the full Latin hypercube or establish representativeness. Record the choice and elapsed time before running any missing sign.
* Verify all pilot replays against the original plus or minus 30% record. Abort on mismatch. Never replace original runs. For each selected route, use the original signed run and regenerate only the missing opposite 30% perturbation from the same draw-specific design shares and expected volume. Match original routes, seed, cohort, controller parameters, network, replication and warm-up. Verify the originally signed and zero-error arms against their published rows and matching route hashes.
* Retain SUMO 1.29.0, the 300 s waiting timeout, one-second steps, four signals, 3,600 s horizon and scheduled cohort [600, 2400). Keep all records, including unfinished trips, trips still waiting to enter, collisions and teleports. Report event counts for the measurement window. Record pilot and extension logs in separate local folders.

## Analysis

The primary descriptive estimand is the equally weighted mean delay at −30% minus delay at +30% within route. Also report each delay relative to the zero-perturbation Webster plan W0. Positive right-minus-reference differences denote larger accrued delay. Keep the full matched sample, count strict improvements, strict deteriorations, ties and same-direction changes for both signs. Report the block and tier comparisons, unchanged-plan controls and residual bounds allowing each open trip zero to 300 or 1,200 additional seconds. Shared programmed actions have a common cost. No population test, direction-of-bias advice or field calibration is planned. This design isolates the sign of an imposed common movement-flow scaling at fixed design shares. It supplies no actual traffic forecast.
