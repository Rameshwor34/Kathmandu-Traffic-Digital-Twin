# R3i. Is actuated control still the low-regret choice when detectors miss vehicles?

**Yes at 10% missed, no at 20%.** Largest mean regret over the nine cases, in seconds per vehicle:

| Missed by both | Uncertainty (volume CV) | Actuated | Max-pressure | Webster, nominal plan | Smallest |
|---|---|---:|---:|---:|---|
| 0% (published R2) | 0.10 | 5.9 | 21.8 | 107.9 | actuated |
| | 0.20 | 6.1 | 39.3 | 127.2 | actuated |
| | 0.30 | 13.2 | 45.2 | 115.9 | actuated |
| 10% | 0.10 | 6.0 | 17.8 | 97.3 | actuated |
| | 0.20 | 9.1 | 30.3 | 116.2 | actuated |
| | 0.30 | 10.0 | 38.3 | 111.5 | actuated |
| 20% | 0.10 | 23.1 | 12.7 | 88.3 | **max-pressure** |
| | 0.20 | 22.8 | 22.4 | 98.9 | **max-pressure** |
| | 0.30 | 18.6 | 29.2 | 102.9 | actuated |

Exploratory, synthetic demand. The [rule](../../../methodology/realism.md) was fixed before the runs: actuated had
to have the smallest value in all three tiers. The 0.20 row at 20% missed is a near tie. In that row, [both blocks separately](../../../paper/review/risk.csv) favour actuation, whereas pooling case means before taking the maximum favours max-pressure. Only three discrete loss settings are compared.

- In the two tiers that fail, actuated's largest regret is toward the centre at 2,500 veh/h (23.1 and 22.8 s).
  Its regret also rises in the other 2,500 veh/h cases, to 4.6 to 18.6 s, and stays at or below 13.0 s at lower volumes.
- Actuated still has the lowest mean regret in 14 of 27 cases at 20% missed.
- Regret is relative to the best arm, so a smaller value at 10% than at 0% does not mean less delay.
- 6,912 runs, none failed, no signal violations. Two collision involvements, both at 20% and CV 0.30.
- Settings were not retuned for missed vehicles. Misses are independent, which real detector faults are not.

[Cases](cases.csv), [summary](summary.csv). `python scripts/run_r2_missed.py analyse` rebuilds both.
