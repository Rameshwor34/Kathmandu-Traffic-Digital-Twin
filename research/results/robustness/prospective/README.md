# A fresh test of early stopping

**The pooled procedure abstained after all 213 eligible extensions.** Actuation had the smallest recorded maximum case-mean regret (35.46 s versus 66.89 s for pressure). Its two open runs came from the same north–south draw at nominal 2,500 veh/h. Seeds 180085 and 180086 left 34 of 2,384 and 20 of 2,463 scheduled trips unfinished. With independent, unrestricted additional delays on those trips, the ranking can reverse.

## What the rule spent

The logged order was actuation (12 jobs), pressure (15), Webster (39), fixed time (69) and coordination (78). The provisional leader changed from actuation to pressure and back after the first two batches. No jobs remained for a separate audit. No certificate was issued, so the pooled check cannot estimate a false certification rate.

| Sample | Follow-ups requested | Steps from restart | Full follow-up steps | Outcome |
|---|---:|---:|---:|---|
| Pooled, live | 213 / 213 | 1,237,530 | 1,237,530 | Unresolved |
| Block 1, replay | 108 / 108 | 639,600 | 639,600 | Pressure ahead, unresolved |
| Block 2, replay | 10 / 105 | 55,330 | 597,930 | Actuation certified, worst gap −22.58 s |

The fewest-jobs replay gave the same order and counts in each row. Full follow-up confirmed the block 2 choice. These comparisons exclude the common 2,592,000 first-pass steps. The counts measure simulated steps only. The two blocks are subsets of the pooled sample and provide no estimate of typical runtime savings.

Across 724,705 controller-specific scheduled records, 1,733 trips remained unfinished and 2,213 never entered by the final cutoff. There were 6,358 teleport starts over recorded runs, including 1,621 in the measurement window. One pressure stage was unvisited in the first hour on seed 180140. We observed no collision involvement, monitored timing violations, short all-red intervals, detector warnings or unsafe warnings. The simulator environment reported a possible PyArrow version mismatch (26.0.1 versus libarrow2300). The independent trip audit used the standard library to read XML. These observations cannot establish safe operation.

**Exploratory sensitivity.** A one-hour additional cost limit per open record leaves a 31.43 s guaranteed advantage for actuation on this panel. The first whole-second cap admitting a reversal with the recorded means is 55,101 s. The adjacent gaps are smaller than the 0.002 s input rounding allowance. The signs at 55,090 and 55,111 s survive that allowance. Interpret this as roughly 15.3 hours under the specified mathematical model. It is neither a predicted clearance time nor a reason to replace the primary result.

## What was fixed before the runs

The [plan](plan.md) at [93e7867](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/commit/93e7867) follows the [exploratory stopping exercise](../challenge/stopping.md). The new schedules test that rule on the same uncalibrated map. They supply no independent city, team or field replication.

Nine cases each have two four-draw Latin hypercube blocks. Each draw has two departure schedules shared across fixed time (F), coordination (C), actuation (A), 30-second pressure (P30) and nominal Webster (W). All 144 route hashes and seeds are distinct from those in the original R2 high tier. The 720 one-hour simulations use SUMO 1.29.0, one-second steps, a 300 s waiting timeout and no imposed detector misses.

We score departures scheduled in [600, 2400) s. A vehicle that never entered contributes its wait through the cutoff. The other records contribute departure delay plus time loss. For each draw, average the two run means and subtract the smallest controller average on that draw. Average those differences within each case and take the maximum across cases. A smaller value is better. Every draw has equal weight within case, even when cohorts differ in size.

The [trace](trace.csv) records decisions before launching the next batch. Each batch reruns every initially incomplete cohort of one controller from zero until clearance or 7,200 s. A strict negative gap guarantees a unique minimiser against all independent nonnegative additions on open trips. A zero gap permits a tie. An infinite gap means the candidate itself has an open trip and its regret has no finite upper bound. The calculation uses millisecond-rounded means. A replay independently checks each finite decision by clipping the costs at a complete alternative and solving the bounded problem.

## Reading and reproducing the files

- [Runs](runs.csv) gives paired inputs, first-hour results and final values prefixed with `end_`. Complete first-hour cohorts keep their measurements. [Inputs](inputs.csv) records SHA-256 after normalising line endings to LF.
- [Scores](scores.csv) and [allocation](allocation.csv) use block 0 for the primary pooled comparison. Blocks 1 and 2 are retrospective replays, as is the fewest-jobs ordering. The column `after_audit` gives the lowest recorded regret even when no decision is certified.
- [Quality](quality.csv) counts records across arms and schedules, including repeated departures across controllers. Teleports and collision involvement use the measurement window. The `all_` fields cover the recorded run. Stage visits cover the first hour. The lane coverage diagnostic applies only to the external network.
- [Sensitivity](sensitivity.csv) is a post hoc calculation on the final pooled panel. For a cap H in seconds per open trip, add up to H times each run's open fraction to that run mean. The shared-panel bound in the paper maximises the pairwise regret gap. The script constructs one assignment that attains each reported maximum and searches integer caps by bisection. Increasing H expands the admissible set. No finite cap is assumed in the planned test.

Run `python scripts/analyse_prospective.py` from the repository or review archive with NumPy installed. Run `python -m pytest -q tests/test_robustness/test_prospective.py` for fault injection. Both commands use the published tables without launching SUMO.

For a full rerun, use a separate checkout with the original R1 inputs, R2 environment and SUMO 1.29.0. Run `python scripts/run_prospective.py --workers 12`, then the offline check. Run `python scripts/check_prospective_xml.py` to compare the route hashes, counts, delays, completion times, residuals and warning counts against local simulator outputs. The raw cache stays local. Regenerating the summaries with `--write` replaces the reference files.
