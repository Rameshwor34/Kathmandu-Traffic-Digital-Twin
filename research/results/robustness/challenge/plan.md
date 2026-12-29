# Adversarial reanalysis of b857eb2

This is a post hoc challenge, prompted by the observed R1 interval sensitivity and heavy simulator intervention. Freeze in Git before running new simulations. Do not change cf6f1f7, add trials to the Cologne transfer experiment, retune any controller or replace any reported outcome.

## Kathmandu

Hold the 576 R2 high-tier route schedules fixed, with no imposed sensor misses, nine cases, two blocks of 16 draws and two replicates per draw. Use the original actuation setting (180 s, 5 s gap) and compare pressure decisions every 30 or 20 s. The latter is the original S8 pressure setting. Cross the interval with a 300 s waiting-time teleport threshold or disabled waiting-time teleportation. Reuse the original 300 s results for actuation and pressure at 30 s. Run 576 pressure 20 s schedules at 300 s and 1,728 schedules at disabled timeout (three settings). Retain all failures and anomalies. No optimisation or extra candidates.

Use the original one-second step, SUMO 1.29.0, matched seed and digest, [600,2400) scheduled cohort, one-hour arrivals and delay definition. Assess one hour and extend every newly incomplete cohort from the same inputs to an empty simulation or second 7,200. Store both trip records locally when extended. Verify completed arrivals, nonnegative increments to XML precision, cohort identity, timing, collisions, teleports and warning counts. Report censoring and treat invalid or unsafe panels as diagnostic. Disabling the waiting timeout can induce gridlock. Neither policy is an estimate of field behaviour.

Compare actuation against each pressure setting separately under matched timeout rules. Never combine mismatched timeouts. Report pooled and block-specific paired wins, equal-case delay and maximum case-mean regret, always re-forming the draw minimum. Separate the observed choice, finite sensitivity (300, 1,200, 3,600 s per outstanding record) and whether a positive lead is guaranteed for arbitrary nonnegative residuals. At 300 s only, also substitute 20 s for 30 s in the original five-way comparison. The two-arm study cannot certify a five-arm ranking when the timeout is disabled. Treat a 2 s difference as descriptive. Report all cells, no new hypothesis tests or claims of an independent demand replication.

## Recorded evidence

Audit the unbounded result algebraically and with direct constructions. Challenge the reference minimum, mean-delay comparator, weighting of cases and sensitivity to influential draws. Inspect the concentration of interventions, timing and demand design on the eight-signal network using recorded outcomes and logs. Keep the transfer test closed. These analyses are explanatory and post hoc.
