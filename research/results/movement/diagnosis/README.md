# Which setting made the fallback worse on fresh seeds?

**The runs do not point to either one.** The fallback differs from bounded
DQN in two settings. We changed them one at a time on the same 36 synthetic
cases. None of the 20 estimated effects has an interval that excludes zero,
and every policy's measured teleport starts came from at most four runs.
We made no controller change on this evidence.

This is an exploratory diagnosis. It was designed after the
[replication](../replication/) results were known and reuses those seeds
(401 to 412), so it cannot confirm or select a policy.

## Design

| Policy | Switching margin | Wait that triggers priority | Source |
|---|---|---:|---|
| `bounded` | learned, 8 or 12 | 60 s | replication |
| `bounded150` | learned, 8 or 12 | 150 s | new |
| `deadline` | fixed, 10 | 60 s | new |
| `fallback` | fixed, 10 | 150 s | replication |

All four policies saw identical route files at 3,000 vehicles/h: three demand
patterns, 12 seeds, 36 runs each.

## Results

| Policy | Measured starts | Runs affected | Full-run starts | Incomplete trips | Mean delay (s) |
|---|---:|---:|---:|---:|---:|
| `bounded` | 9 | 3 | 29 | 1,078 | 225.960 |
| `bounded150` | 20 | 4 | 68 | 1,073 | 222.673 |
| `deadline` | 36 | 3 | 82 | 1,332 | 228.913 |
| `fallback` | 13 | 4 | 54 | 1,171 | 225.596 |

Change in measured starts per run, with 95% bootstrap intervals over the
12 whole seeds:

| Change | Mean | Interval |
|---|---:|---:|
| Fix margin, limit 60 s | +0.750 | −0.250 to +2.083 |
| Fix margin, limit 150 s | −0.194 | −1.028 to +0.556 |
| Raise limit, learned margin | +0.306 | −0.222 to +1.056 |
| Raise limit, fixed margin | −0.639 | −2.028 to +0.361 |
| Interaction | −0.944 | −2.694 to +0.444 |

The sign of each setting's effect depends on the other setting. With events
this clustered, that pattern is also what chance can produce. The intervals
are pointwise and not adjusted for the 20 comparisons. Mean delay moved by
about 3 s in either direction, again with intervals spanning zero.

**Where the starts happen.** Of the 233 full-run starts across the four
policies, 131 were on four lanes of two roads: `171215516#0_1`,
`171215516#1_1`, `172138201#0_1` and `172138201#1_1`. All four policies had
starts on each of them. That is consistent with a shared bottleneck in the
network or its assumed lane use, but these counts cannot show the cause.

## What follows

- Tuning the margin or the limit on these seeds would fit noise. Using the
  seed-to-seed spread of fallback minus bounded (standard deviation
  0.69 starts per run over 12 seeds), a normal approximation gives roughly 240
  paired seeds to detect a halving of the `bounded` rate with 80% power.
- The next useful evidence is physical: receiving-lane storage and lane use
  from the [field check](../../../../docs/corridor-field-check.md#3-lane-lengths-and-queues).
- Actuated control remains the demo default.

## Evidence and reproduction

[Runs](runs.csv) and [warnings](events.csv) cover the two new arms. The other
two arms are read from the replication tables. [Summary](summary.csv),
[effects](effects.csv) and [lane counts](lanes.csv) are derived from both.
The 72 new runs were executed on Windows and again on Linux with SUMO 1.29.0.
Every recorded metric matched.

```powershell
.\.venv\Scripts\python.exe scripts/report_recovery.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_fallback_diagnosis.py
```

To rerun the simulations, prepare the [movement study environment](../reproduce.md)
and the replication routes, then run `scripts/study_recovery.py --replay --workers 6`.
