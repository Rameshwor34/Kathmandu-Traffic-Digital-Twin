# S8 corridor results

**Max-pressure led at lower demand. The evidence for a change in leader at
higher demand depends on the traffic pattern.** These are simulated results
on synthetic demand. Field signal operation, lane use and traffic counts
remain unverified.

The [protocol](../../methodology/s8.md) fixed the tuning rule and comparisons
before evaluation. Each cell below is the lowest mean delay in seconds per
scheduled vehicle over 12 shared seeds. Ranking first does not establish a
statistically significant advantage. See [summary.csv](summary.csv) for
unrounded estimates, percentile intervals and ranks for all five alternatives.

| Scheduled veh/h | Balanced | North–south | To centre |
|---:|---|---|---|
| 1,000 | Max-pressure 28.7 | Max-pressure 29.5 | Max-pressure 27.6 |
| 1,500 | Max-pressure 36.3 | Max-pressure 37.9 | Max-pressure 34.5 |
| 2,000 | Max-pressure 46.5 | Max-pressure 51.9 | Max-pressure 49.2 |
| 2,500 | Actuated 72.8 | Actuated 78.5 | Max-pressure 93.0 |
| 3,000 | Webster 213.9 | Actuated 245.9 | Actuated 287.0 |

## Paired evidence

- Through 2,000 veh/h, max-pressure beat actuated control in all nine cells
  with Holm-adjusted p < 0.05. At 2,500 none of the three differences cleared
  this threshold. This leaves the relative performance uncertain.
- At 3,000 veh/h actuated control had lower mean delay than max-pressure in all
  three patterns. Only the balanced comparison cleared the threshold. Webster
  ranked first there. The tested westbound offsets improved mean delay over the
  equal-cycle fixed plan in four cells, none with adjusted p < 0.05.
- [Comparisons](comparisons.csv) report first minus second, a paired bootstrap
  interval and exact signed-rank p-values. Adjustment covers 40 tests within
  each pattern and level. [Rank agreement](stability.csv) across the 105 pairs
  had median Kendall τ-b of 0.8 and range 0.2–1.

## Growing load and simulation limits

Check [diagnostics](diagnostics.csv) alongside each estimate. A zero in
`growing_seeds` means every seed passed the load check. The other cells
contain at least one seed with a growth ratio above 1.25. This affected
341 runs. At 3,000 veh/h **every** controller and pattern had growing load
on at least one seed. Compare those delays only at the specified horizon.

SUMO reported 1,439 teleport starts during measurement. Teleports can
release blocked traffic and distort performance. The analysis keeps all
matched runs. Across controller runs, 37,350 cohort trips were unfinished
on the network and 14,513 had never entered. Their delays are lower bounds.
No collision involvements were counted during measurement and the signal
monitor detected no timing violations. These checks do not establish field safety.

[Evidence ledger](../../paper/claims.csv) · [Input and table hashes](manifest.json)
