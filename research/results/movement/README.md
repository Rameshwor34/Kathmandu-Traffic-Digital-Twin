# Turn-aware traffic control

Across 180 matched SUMO cases, the bounded Double DQN hybrid reduced mean
delay by 19.34 s against actuated control and 29.97 s against max-pressure.
It won 167 and 175 paired cases respectively. The 95% seed-bootstrap
intervals for the reductions were 15.11–23.47 s and 24.70–34.87 s.
All 144 hybrid runs below 3,000 vehicles/h had zero measured teleports.

| Controller | Mean delay (s) | Mean queue (vehicles) | Measured teleports | Incomplete trips |
|---|---:|---:|---:|---:|
| Original movement rule | 74.14 | 22.14 | 2 | 693 |
| Bounded DQN hybrid | 76.09 | 22.27 | 10 | 964 |
| Same priority with fixed margin | 76.10 | 22.19 | 6 | 896 |
| First movement hybrid | 88.48 | 24.65 | 13 | 1,274 |
| Actuated | 95.44 | 29.71 | 9 | 729 |
| Max-pressure | 106.06 | 30.38 | 66 | 2,035 |

The neural contribution remains uncertain. Replacing the learned margin
with a constant while retaining 60-second priority changed mean delay by
less than 0.01 s. The paired interval for hybrid minus fixed margin spans
−3.01 to +3.02 s. The original rule also omits the new priority override.
Its lower mean delay and fewer incomplete trips make it a useful benchmark.

## High demand

At 3,000 vehicles/h the hybrid averaged 214.87 s on the original 36 cases,
against 251.01 s for actuated and 331.57 s for max-pressure. The ten
measured teleports were jams in three runs. Nine vehicles followed the
short receiving-lane route in the [first investigation](investigation.md).
The [lane modification](merge.csv) tested there made matters worse.

On [12 additional cases](fresh.csv) using seeds 301–304 the hybrid beat
both baselines on delay every time, averaging 203.48 s against 310.02 s
and 351.86 s. Six measured teleports occurred in one centre-bound run.
These seeds were unused for the bounded controller's development. Later
experiments informed by these results are exploratory.

[Paired comparisons](final.csv) use the label `hybrid` for the bounded
controller and `deadline` for the fixed-margin version. See the
[per-run metrics](final_runs.csv), [teleport log](final_events.csv),
[arterial variant](arterial.csv) and [reproduction steps](reproduce.md).
These are synthetic simulations. Delays for unfinished trips are lower
bounds, and the controller assumes known demand and turn information.
