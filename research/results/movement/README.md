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

A later [replication](replication/) on fresh seeds did not confirm the fallback's
advantage. The [diagnosis](diagnosis/) found no setting that explains the difference.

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

## Overload fallback

**Update from the [prospective replication](replication/).** Across 36
fresh pairs, the fallback produced 13 measured teleport starts versus
nine for bounded DQN. The paired interval includes zero. The earlier
reduction below did not generalize reliably to the new seeds.

The [scheduled policy](scheduled.csv) uses the bounded hybrid through
2,500 vehicles/h and a deterministic rule at 3,000. The rule uses a fixed
pressure margin of 10 and gives an overdue competing stage priority at
150 s. The two western intersections retain detector control at high load.
The policy chooses by scheduled volume before each simulation. The
comparison reuses the corresponding 144 bounded and 36 fallback runs.
In this table only, the scheduled policy is labelled `hybrid`.

Mean delay was 73.74 s across the original 180 cases, with 711 incomplete
trips and one measured teleport. It beat actuated in 173 paired cases and
max-pressure in 177. The estimated 2.36 s improvement over bounded DQN has
a paired 95% interval from −0.18 to 5.06 s. The fallback was selected after
reviewing these cases. The new runs test only the 3,000 vehicles/h setting.

The [overload comparisons](overload.csv) keep the original 36 cases and
additional 12 separate. The following totals cover all 48 at 3,000 vehicles/h.
The 300-second SUMO waiting threshold, routes and network were unchanged.

| Policy | Measured starts | Full-run starts | Incomplete trips |
|---|---:|---:|---:|
| Bounded DQN | 16 | 81 | 1,240 |
| Deterministic fallback | 2 | 37 | 977 |
| Protected-turn extension | 2 | 40 | 967 |
| Longer final turn | 21 | 96 | 1,268 |
| Longer feeder and right turn | 37 | 238 | 2,183 |
| Lane waits of 90 s | 3 | 78 | 1,096 |
| Lane waits of 180 s | 2 | 50 | 1,056 |
| Redistributed turn minimums | 9 | 101 | 1,368 |

The fallback averaged 203.08 s on the original high-demand cases and
206.42 s on the additional cases. In the latter group it cost 2.94 s
relative to bounded DQN. Two measured events remain, both centre-bound.

* Seed 201 at 2,057 s involved a yielding right turn from Durbar Marg
  lane `169442477_2` towards `165226102#1`.
* Seed 304 at 1,913 s involved a jam on `171215516#0_1` upstream of the
  short receiving lane. The route traverses that lane-change corridor.
  The warning alone cannot identify the cause of the queue.

The other 35 fallback starts occurred outside the measurement window.
The [run data](overload_runs.csv) and [event records](overload_events.csv)
include those starts. None of these interventions eliminated spillback.

### What happened during the two remaining waits

We replayed both centre-bound cases under the same fallback controller
and recorded [one sample per second](fallback_trace.csv) for each vehicle's
last 300 seconds of waiting. Both runs reproduced the archived route hashes,
metrics and warnings. These are synthetic SUMO observations from the same
two cases, so they do not independently validate the policy.

| Seed | Sample times (s) | Immediate receiving lane | Samples with a halted vehicle | Samples with every vehicle halted |
|---|---|---|---:|---:|
| 201 | 1758–2057 | `165226102#1_0` | 248/300 | 145/300 |
| 304 | 1614–1913 | `171215516#1_1` | 300/300 | 259/300 |

At Durbar Marg, right-turn link 24 had 24 protected green samples,
29 permissive green, nine yellow and 238 red. The receiving lane had
at least one halted vehicle in all 53 green samples. The turning vehicle
remained within 0.14 m of the lane end. A green indication alone did
not resolve this wait. A halted vehicle somewhere on the receiving lane
does not establish whether its entrance was blocked.

On seed 304, the immediate receiving lane held 12–14 vehicles throughout
the wait. The 18.95 m link `1053862210` is farther downstream. The trace
cannot identify where the queue started. The [field checks](../../../docs/corridor-field-check.md#3-lane-lengths-and-queues)
therefore cover both the upstream queue and the short link.
