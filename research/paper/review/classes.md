# Who received less delay on the same departures?

**Actuation had lower recorded mean delay for each of five synthetic vehicle types.** A small majority of motorcycles, cars and tempos nevertheless incurred less delay under pressure control. Buses and trucks had small majorities under actuation. These comparisons describe simulated vehicle records. Occupancy, passenger welfare and demographic equity cannot be inferred.

This is a post hoc analysis of the [fresh demand study](../../results/robustness/prospective/plan.md). It uses the same 144 schedules and both replicates per draw. A denotes actuation and P30 denotes pressure with a 30 s decision interval. We matched 144,941 scheduled vehicles by seed and vehicle ID, including uninserted records. No selection rule was changed.

## Frequency and size of the paired differences

| Vehicle type | Scheduled | A lower | P30 lower | Same | P30 − A, vehicle mean (s) | P30 − A, equal schedules (s) |
|---|---:|---:|---:|---:|---:|---:|
| Motorcycle | 64,860 | 32,172 | 32,657 | 31 | 19.49 | 12.55 |
| Passenger car | 36,850 | 18,346 | 18,480 | 24 | 19.33 | 12.25 |
| Tempo | 14,002 | 6,981 | 7,013 | 8 | 18.05 | 13.48 |
| Bus | 14,892 | 7,658 | 7,225 | 9 | 34.04 | 17.20 |
| Truck | 14,337 | 7,341 | 6,983 | 13 | 24.57 | 13.08 |

The mean advantage depends on the size of each difference. For the motorcycles with lower recorded delay under A, that advantage averaged 131.84 s. For those with lower delay under P30, the corresponding average was 91.16 s. P30 led on 50.35% of motorcycle records overall. Its share moved from 50.88% in the first draw block to 49.80% in the second. All five mean differences remained positive within each block under both weighting schemes. The vehicle mean combines all vehicles of one type. The equal-schedule mean first computes a difference within that type on each schedule, then gives each schedule the same weight.

## How incomplete trips affect the comparison

| Vehicle type | A unfinished | A never entered | P30 unfinished | P30 never entered | Controller with a strict majority | Lower delay already secured |
|---|---:|---:|---:|---:|---|---:|
| Motorcycle | 19 | 0 | 29 | 34 | P30 | 32,657 |
| Passenger car | 17 | 0 | 21 | 20 | P30 | 18,480 |
| Tempo | 4 | 0 | 2 | 7 | P30 | 7,013 |
| Bus | 4 | 0 | 12 | 7 | A | 7,656 |
| Truck | 10 | 0 | 6 | 12 | A | 7,334 |

The last column counts strict comparisons where the lower-delay trip already finished. Its cost is fixed. Keeping completed costs unchanged and adding only nonnegative delay to open trips cannot reverse any of those comparisons. Each count exceeds half the original type total, even with all ties and open leaders omitted from the numerator. The resulting majority is conditional on the recorded centisecond costs, schedules and simulator settings. Because actuation has open records in every type, unrestricted residual costs could reverse every reported mean advantage. A majority of lower delays supplies no certificate for the mean or maximum case-mean regret.

The 144,941 records share traffic conditions and controller decisions. They are dependent, and the two draw blocks overlap the pooled analysis. Vehicle classes vary in routes, sample sizes and simulator characteristics. The experiment has no passenger counts, no class-specific causal intervention and no verified representation of motorcycle filtering. The original 300 s teleport timeout also affects the recorded costs.

## Comparison with published work

[Tan et al. (2026), Transportation Research Part B 204, 103387](https://doi.org/10.1016/j.trb.2025.103387) examine uneven connected-vehicle penetration across routes and report delays for connected and unconnected cars in Sections 5.4–5.5 of their [published paper](https://repository.tudelft.nl/file/File_4b9fc3c3-7683-458d-ab8a-79d00e450912). Their Amsterdam corridor motivates inspecting who experiences a change in delay. The Kathmandu grouping uses synthetic vehicle types with no imposed detector misses. We compare existing controllers, with no implementation of their CV-MP algorithm. Their connectivity effects cannot be transferred to the type comparison here.

## Reproducing the results

The [schedule table](classes.csv) has five rows per seed. The [summary](class_summary.csv) uses block 0 for the pooled analysis and blocks 1 and 2 for draws 0–3 and 4–7 respectively. The route XML supplies the type and scheduled departure within [600, 2400) s. Use the final trip file for each arm, retaining the one-hour record if the cohort had completed. For a trip that entered, add departure delay to SUMO time loss. For a scheduled trip missing from the trip output, charge the elapsed time from scheduled departure through that run's stop. An unfinished trip has a negative arrival time. A completed trip has a nonnegative arrival.

Columns ending in `_cs` are integer centiseconds. For each controller, `_saved_cs` sums the absolute differences only on the records where it incurred less delay. The difference of these two sums must equal the difference in total costs. The `_lower_closed` counts require completion for the lower-delay controller alone. Ties at recorded precision remain in the denominator.

Run `python scripts/review_classes.py` from the repository root to rebuild the summary in memory and reconcile the cohort counts, unfinished and uninserted totals and both rounded mean delays with the [published run panel](../../results/robustness/prospective/runs.csv). These aggregate checks cannot independently prove the assignment of vehicle IDs to types. Run `python scripts/review_classes.py --xml` with the retained prospective route and trip XML to reconstruct the schedule table and check both files exactly. Neither command launches SUMO. The optional `--xml --write` mode replaces both CSVs. Run `python -m pytest -q tests/test_robustness/test_review_classes.py` for synthetic and fault-injection checks.
