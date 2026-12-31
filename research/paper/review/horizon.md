# What changes when the clock starts at the scheduled departure?

**After follow-up, actuation had lower mean elapsed time than pressure on 71 of 144 schedules. On 12 of those schedules actuation had fewer strict vehicle-level wins than losses and a higher 95th percentile.** All 12 had complete cohorts for both controllers. Seven also had no recorded teleport starts in either run. This is a post hoc comparison of paired synthetic vehicles on the [fresh panel](../../results/robustness/prospective/).

## Two clocks and three populations

For each scheduled vehicle we compare two quantities measured in seconds.

* **Accrued delay** uses SUMO time loss plus insertion delay. A vehicle still outside the network contributes its elapsed wait through the stop.
* **Scheduled elapsed time** is the recorded arrival time minus the scheduled departure time. For a vehicle still travelling or never inserted, substitute the simulation stop for arrival. This includes time spent moving, as well as time waiting outside. We retain SUMO's recorded arrivals after any simulator interventions.

[Nguyen et al., Supplement S7-F](https://arxiv.org/pdf/2611.27435#page=30) examine the effect of excluding late scheduled departures, including an Ingolstadt check with a 240 s buffer. We apply a 240 s cut to the end of our **cohort**. The standard window [600, 2400) s already ends 1,200 s before the initial stop. The early subset [600, 2160) s ends 1,440 s before it. This tests a change in departure mix as well as exposure to censoring. The interventions, traffic and time windows differ from their study.

We also compute each outcome using only the vehicles that finished under the corresponding policy. This intentionally allows different sets of vehicles across controllers. It shows how the estimand changes under completion-based selection. It cannot establish the bias against eventual outcomes, which remain unknown.

## How much does the ranking change?

Maximum case-mean regret in seconds per vehicle. A is actuation and P is 30 s pressure. All five arms compete, with the reference recomputed within each comparison. Each run receives equal weight. Each draw averages two matched schedules.

| Horizon and group | Delay A | Delay P | Elapsed A | Elapsed P |
|---|---:|---:|---:|---:|
| One hour, all | 19.02 | 42.93 | 18.15 | 40.30 |
| One hour, early | 19.52 | 43.84 | 18.66 | 41.45 |
| One hour, completed | 17.27 | 23.99 | 17.50 | 23.95 |
| Follow-up, all | 35.46 | 66.89 | 36.11 | 67.00 |
| Follow-up, early | 34.25 | 65.24 | 34.88 | 65.37 |
| Follow-up, completed | 35.46 | 66.89 | 36.11 | 67.00 |

Actuation minimised observed pooled regret throughout. After follow-up, pressure led in block one and actuation in block two under both clocks and all three populations. For the standard cohort, elapsed regrets were 67.18 and 65.97 s for actuation and pressure in block one, and 60.41 and 82.70 in block two. These are recorded values. The unrestricted test on the pooled primary outcome still abstained.

The early group retained 125,545 of 144,941 records per arm. At one hour, mean elapsed time for the full cohort was 227.95 s under actuation and 239.73 s under pressure. The respective completed-only means were 214.04 s and 221.38 s. Thus the difference shrank from 11.78 to 7.35 s. Actuation had 1,742 still travelling and 1,728 never inserted, compared with 1,986 and 2,189 for pressure. At follow-up these counts became 54 and zero for actuation and 70 and 80 for pressure.

## A lower mean can conceal a slower upper tail

At follow-up we matched each vehicle by route file and ID. Elapsed time was strictly lower under actuation for 69,527 records, lower under pressure for 69,411 and equal for 6,003. These counts give more weight to busy schedules than the mean of run means does. Of the 71 schedules favouring actuation on mean elapsed time, 16 had fewer strict wins than losses for actuation and 23 had worse 95th percentiles. The 12 with both conflicts split six in each block. In contrast, on accrued delay pressure led on the mean in 73 schedules but had a worse 95th percentile in 31 of them.

For example, both controllers completed all 868 scheduled trips for seed 180043 with no recorded teleport starts. Actuation cut mean elapsed time by 5.49 s, yet its 95th percentile was 289.4 s against 279.6 s for pressure. Of those matched records 404 were faster, 425 slower and 39 tied under actuation. The example illustrates a conflict, and its effect size should not be generalised.

A strict win uses the two recorded costs for the same ID. Ties include joint censoring. We take the nearest-rank 95th percentile of each controller's distribution separately. The slowest vehicles can differ across controllers. Vehicle counts say nothing about occupancy, person delay, equitable outcomes or the physical paths of vehicles SUMO moved past a blockage. We have no observed free-flow counterfactual or field-calibrated speed distribution.

## Reproduction

* [Run totals](horizon_runs.csv) report counts and integer centiseconds for cohort totals, completed totals and percentiles. [Matched counts](horizon_pairs.csv) cover the standard cohort. [Scores](horizon_scores.csv) and [conflicts](horizon_conflicts.csv) report both blocks separately and pooled (block 0). The horizon column gives the maximum permitted time. Complete first-hour cohorts keep their original results. Incomplete ones ran to clearance or second 7,200. The completed-only score rows retain full counts and report the denominator actually used in the `used` column. The unfinished and outside percentages divide their respective counts by the entire corresponding scheduled cohort.
* Run `python scripts/review_horizon.py` from the repository or archive with NumPy. The offline check reconciles standard-cohort counts and mean delay against all 720 published runs at both horizons. Calculations use exact centisecond totals before division, while the main study used means rounded to milliseconds. Small differences at the last displayed digits can follow. Run `python -m pytest -q tests/test_robustness/test_review_horizon.py` for additional checks.
* The local command `python scripts/review_horizon.py --xml` also rebuilds aggregates from 144 hashed route files and 933 compressed trip files using three workers. It checks schedule consistency, durations, unchanged finished records and nondecreasing elapsed times. Include `--write` only to replace reference tables. This uses no additional simulations. The offline files cannot independently recover vehicle-level pairs or verify raw arrivals.
