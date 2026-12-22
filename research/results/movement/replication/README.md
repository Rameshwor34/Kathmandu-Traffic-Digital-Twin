# Did the fallback reduce overload teleports on fresh seeds?

**The new runs did not confirm a reduction.** At 3,000 vehicles/h, the
deterministic fallback produced 13 measured teleport starts and bounded DQN
produced nine. The paired difference was **+0.111 starts per episode**
(95% seed bootstrap interval −0.222 to +0.500). The interval includes
zero. The experiment does not establish which policy is better.

The [evaluation plan](../../../methodology/fallback_replication.md) was
published at [fb3b0c5](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/commit/fb3b0c5)
before the runs. We kept the earlier 48 exploratory cases separate.
These 36 new pairs use synthetic demand on the same Narayanhiti North
network. They test generalization across random seeds only.

## What changed

| Outcome across 36 episodes per policy | Bounded DQN | Fallback |
|---|---:|---:|
| Measured starts, seconds 600 to 2399 | 9 | 13 |
| Episodes with a measured start | 3 | 4 |
| Starts during the subsequent drain | 20 | 41 |
| Starts across the entire simulation | 29 | 54 |
| Incomplete trips out of 53,995 scheduled in the window | 1,078 | 1,171 |
| Of those, vehicles never inserted | 300 | 434 |
| Mean delay per case, seconds | 225.960 | 225.596 |
| Measured collisions | 0 | 0 |

There were no warm-up starts. A teleport start records SUMO moving a
vehicle after a prolonged wait. The event counts cover all vehicles in
the time window. Trip metrics instead follow vehicles scheduled to depart
in that window through the end of the simulation. Incomplete trips include
vehicles never inserted, and their delays are lower bounds.

The fallback reduced measured starts in two pairs, increased them in
three and tied in 31. Mean delay changed by −0.364 seconds (95% interval
−15.696 to +16.198). Differences below are fallback minus bounded DQN.

| Demand pattern | Bounded starts | Fallback starts | Mean delay difference |
|---|---:|---:|---:|
| Balanced | 0 | 0 | −17.739 s |
| North–south | 0 | 1 | +12.438 s |
| Toward the centre | 9 | 12 | +4.210 s |

![Paired differences in teleport starts and mean delay for every seed](paired.png)

**Exploratory sensitivity check.** In the centre-bound seed 411 pair,
the fallback had five measured starts and bounded DQN had none. Across
all 12 ways to omit a single seed and its three patterns, the difference
in total measured starts ranged from −1 to +7. Omitting seed 411 alone
reverses the sign. The primary result retains all seeds. Both the sparse
events and the small number of independent seeds limit precision.

## Evidence and reproduction

- [Runs](runs.csv) include each route SHA-256, scheduled cohort and outcome.
- [Warnings](events.csv) record all 83 starts, their time, lane and reason.
- [Policy totals](summary.csv) and [paired comparisons](contrasts.csv)
  separate each pattern from the combined result. Only the combined
  teleport comparison has a predefined decision rule.

To check the published tables without SUMO, run from the repository root
with the project Python environment. Add `--plot` to redraw the figure.

```powershell
.\.venv\Scripts\python.exe scripts/report_replication.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_fallback_replication.py
```

For a new execution, first prepare the [movement study environment](../reproduce.md),
including the S8 inputs, parent network, SUMO and libsumo 1.29.0. The
controllers and demand generator are unchanged from `5ed7363`. The runner
adds the new route seeds. Archive any local replication cache you need
before regenerating it.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:SUMO_HOME = (Resolve-Path .venv/Lib/site-packages/sumo).Path
.\.venv\Scripts\python.exe scripts/replicate_fallback.py --workers 6
.\.venv\Scripts\python.exe scripts/report_replication.py --audit-cache
.\.venv\Scripts\python.exe scripts/replicate_fallback.py --replay --workers 8
```

The audit checks routes, simulation settings, warning records and trip
outcomes against local XML and logs. Replay uses the same routes with
fresh controller state and separate output folders. The second execution
matched every run metric and warning. It adds no independent observations.
The bindings warned about a PyArrow version mismatch. This workflow uses
XML, JSON and CSV for the simulation data.

For intentional regeneration, `scripts/report_replication.py --export --plot`
checks the cache before replacing the study tables and chart. Both
intervals resample the 12 whole seeds 10,000 times, keeping all three
patterns together. The offline test also recomputes the primary interval
directly from warning timestamps.
