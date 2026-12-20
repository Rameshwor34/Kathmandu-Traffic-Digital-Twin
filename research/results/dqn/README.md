# M18 follow-up on synthetic SUMO demand

**Keep S8 actuated as the default.** The guarded hybrid fixed the pilot's
severe delays and teleports on its 12 test cases. It still had higher
average delay than actuated and max-pressure over the full S8 matrix.

## Comparison with all five S8 controllers

Each policy has 180 runs covering five volumes (1,000 to 3,000 vehicles/h
in 500-vehicle increments), three patterns and seeds 201–212. The analysis
joins on pattern, volume and seed and verifies the exact route digest
against the 900 archived S8 runs. These are simulations with uncalibrated
demand. Seeds 201–202 were already examined in M18.

| Controller | Mean delay (s) | Mean queue (vehicles) | Measured teleports | Incomplete trips |
|---|---:|---:|---:|---:|
| Actuated | 95.44 | 29.71 | 9 | 729 |
| Max-pressure | 106.06 | 30.38 | 66 | 2,035 |
| Guarded Double DQN | 110.23 | 32.82 | 13 | 1,284 |
| Webster | 128.19 | 41.24 | 26 | 1,816 |
| Fixed-time | 387.34 | 84.73 | 560 | 22,733 |
| Coordinated fixed-time | 398.36 | 88.25 | 778 | 24,550 |

Delay and queue are equally weighted run means. Counts are totals.
Incomplete trips include both vehicles still driving and vehicles never
inserted from the measured cohort. No measured collisions or monitored
signal violations occurred in the hybrid evaluation. All 144 measurement
windows below 3,000 had zero teleport starts.

The [paired comparison](comparison.csv) reports hybrid minus comparator
delay. The hybrid averaged 14.79 s more than actuated (95% bootstrap
interval 11.22 to 18.19) and 4.17 s more than max-pressure (0.30 to 8.07).
Intervals resample whole seed groups 10,000 times, retaining the paired
patterns and demand levels. They describe simulation variability only.
The two-seed pilot has no interval. The original S9 manuscript is unchanged.

## Frozen pilot audit

Run `python scripts/dqn_study.py` with the local S8 cache and M18 weights
(regenerate with `python scripts/train_m18.py`). All 12 original test episodes
matched their route hashes, delay, mean queue and teleport totals. The
[per-run audit](pilot.json) counts completed green decisions over 3,600 s.
These are controller decisions, with signal safety monitored separately.

| Signal | Greens ending at 6 s | All completed greens |
|---|---:|---:|
| 313286659 | 1,346 | 2,101 |
| durbar_marg | 3,749 | 3,817 |
| 31151322 | 781 | 1,665 |
| 296319783 | 2,084 | 2,598 |

Aggregate actions looked balanced (10,127 holds and 10,181 advances).
At Durbar Marg 98.2% of completed greens lasted just six seconds. Each
change costs another five seconds of clearance. Short greens on through
movements leave little time to discharge accumulated queues. No decision
reached the 60-second limit. The pilot shares an absolute stage index across
different junction layouts and counts the same inbound edge for overlapping
turn and through stages. It penalizes accumulated queue over unequal decision
intervals (6 s to hold, 11 s through a change). The audit cannot isolate
the causal effect of each design choice.

TraCI counted 161 starts in the measurement windows, reconciled against
SUMO warnings at timestamps [600, 2400). These comprised 100 jams, 51
yielding delays and 10 wrong-lane events. The most frequent lane was
`-172387586#2_1` (21). Across warm-up, measurement and drain there were
500 starts. In the measured departure cohorts 2,599 trips remained
unfinished on the network and another 429 never entered. The comparison
must check completion alongside teleport counts.
Keep the 300 s teleport threshold, routes, signals and clearance rules fixed.

## Frozen replacement

This is a **hybrid Double DQN and gap-actuated controller**. SUMO handles
cyclic order, detectors and clearance. At the first observed second of a
major green (original program duration over 6 s), the network chooses
native actuation or requests 12 or 18 seconds including the elapsed second.
TraCI overrides can change subsequent gap behaviour. The internal actuated
maximum is 42 s to leave headroom under the 60 s study limit. Completed
greens are checked against the requested minimum and 60 s upper bound.
An early trial with the original maximum produced a 62 s green and was
discarded. The shared safety monitor also checks each displayed transition.

Inputs are stopped vehicles on protected inbound edges, remaining local
queues, local and corridor totals, two occupancy indicators and junction
identity. They are edge counts, so turn intent is approximate. Above two
stopped vehicles on served edges or 20 across the corridor the guard keeps
native actuation. The reward each second is minus the local queue plus
a corridor penalty of 10% of total queue, all divided by 500. Accumulate
discounted rewards between major greens with discount 0.98 per second.
Incomplete final transitions are omitted.

Six random-action rollouts on seed 101 generated 3,224 transitions.
Training used 6,000 batches of 128 with a 32-unit ReLU layer, online
action selection, a target network refreshed every 300 updates and RNG
seed 1820. Retraining reproduced [the weights](weights.json) exactly
on the study machine.

Seed 102 was used for development, including selection of the queue guard.
All rows below cover the same six [validation cases](validation.csv).

| Decision on major green | Mean delay (s) | Full-run teleport starts |
|---|---:|---:|
| Native actuation with 42 s maximum | 76.67 | 0 |
| Always request 12 s | 448.25 | 145 |
| Always request 18 s | 352.87 | 87 |
| Unrestricted learned choice | 164.17 | 33 |
| Guarded learned choice | 68.76 | 0 |

The guard and actuation are substantive parts of the controller. A gain
over the pilot cannot be attributed to neural-network training alone.
The training budget differs from S8. This follow-up is exploratory.

Run these from the project root with the same S8 route cache and SUMO 1.29.0.
The train command writes a candidate under `.ktdt_cache/dqn` and verifies
it against the published weights. Evaluation loads the published version.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
python scripts/dqn_green.py train
python scripts/dqn_green.py validate
python scripts/dqn_green.py test
python scripts/dqn_green.py stress
python scripts/dqn_green.py ablate
python scripts/dqn_green.py additional
python scripts/dqn_sensitivity.py
python scripts/compare_dqn.py
```

## What changed in the original 12 episodes

Mean delay fell from 665.98 to 74.56 s (88.8%). The hybrid improved all
12 pairs. Every measured trip finished and no teleport occurred anywhere
in the simulation, including warm-up and drain. The share of completed
Durbar Marg greens lasting six seconds fell from 98.2% to 17.4%
(437/2,508). The hybrid chose 12 or 18 seconds on 1,383 of 7,463 major
greens. The original policy and hybrid count durations at stage change
requests and observed changes, respectively.

With the learned choices removed, the same 42 s gap controller averaged
70.29 s and also eliminated teleports. The hybrid beat it in only two
of 12 pairs. This reverses the validation ranking. Detector control and
the change in action design explain much of the improvement over the
pilot. There is no demonstrated advantage from adding the neural policy.

## Teleport sensitivity

At 1,500 and 2,500 vehicles/h the 72 measurement windows had zero starts.
Four jam starts occurred after second 3,500 in two centre-bound runs at
2,500 (seeds 205 and 211). Across 72 runs six measured trips remained
unfinished. The original 12 runs are a subset of these 72.

At 3,000 vehicles/h, seven of 36 runs had 13 measured starts (10 jam,
3 yield). Across all 3,600 seconds there were 102 starts (78 jam,
22 yield, 2 wrong lane). Four consecutive lane-1 segments on edges
`171215516#0`, `171215516#1`, `172138201#0` and `172138201#1`
accounted for 39. The [warnings](events.csv) identify where vehicles
blocked, which can be upstream of the actual bottleneck.

The [sensitivity runs](runs.csv) repeat all 36 stress cases and the
two affected lower-volume cases with waiting-time teleportation disabled.
At 3,000, mean delay increased from 295.88 to 297.82 s and incomplete
trips increased from 1,278 to 1,328. In both settings 34 of 36 runs had
load growth above 1.25. Delay for unfinished or uninserted vehicles is a
lower bound. Removing the timer hides symptoms of congestion. The
head-to-head comparison keeps the 300-second rule for every controller.
