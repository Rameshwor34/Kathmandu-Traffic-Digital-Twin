# Prospective check of two motorcycle-share switches

Frozen in Git before generating the new seed outcomes. This is an internal analysis plan, not a registry filing. The discovery results and previous data checks are at revision 9537c18. The two 2,000 veh/h switches survived leave-one-seed-out checks. The centre-bound 2,500 switch failed and stays exploratory. No other cases or targets enter this test.

## Primary

* Test the R1 global actuated and max-pressure settings on the original network with complete detection, the original 300 s teleport timeout and the original endpoint, mean delay per vehicle over the entry cohort. Keep all runs, including congestion. Record uninserted, unfinished, collision, teleport and signal diagnostics. Stop inference for invalid signal timing, measured collisions or mismatched populations.
* Use balanced and centre-bound patterns separately at 2,000 veh/h. Use 40 new seeds 92101 through 92140. None were found in the seed columns of the 51 checked results tables. Keep the fixed sample and publish all outcomes. Each seed supplies both controllers at 45% and 69% target shares, with the original promotion rule and identical departure schedules and edge paths. No retuning. This is independent replication across random draws only.
* Define D as actuated minus max-pressure delay in seconds per vehicle. Positive favours pressure. Report the equally weighted mean D at each mix and the mean paired change D69 minus D45 in each pattern. The family contains six contrasts. Resample entire seed blocks jointly 100,000 times with NumPy PCG64 seed 801137. Use equal-tail percentile intervals at 0.05/12 and 1−0.05/12, a Bonferroni adjustment for six two-sided comparisons. Coverage is approximate. Show seed win counts, block halves and a leave-one-out range for influence.
* A pattern confirms a switch only if the adjusted upper bound at 45% is below zero, the lower bound at 69% above zero and the lower bound for change above zero. A positive change alone supports a relative shift only. No pooling to rescue a failed decision.

## Secondary checks

On the same first 12 seeds per pattern and both mixes, cross the original and R3k separate-turn geometry with full detection and 20% targeted loss. Reuse the matching primary runs. Apply the R3 common vehicle mask to both controllers, without recalibrating timing or demand. Also disable the teleport timeout on the original map with full detection at both mixes. Report descriptive changes against the matched 12-seed primary subset. This is 320 primary and 384 additional simulations. Keep the two grids distinct.

An external network requires separate eligibility checks and separate reporting. No external result can substitute for this confirmation or field calibration.
