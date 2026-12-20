# M18 follow-up on synthetic SUMO demand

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
```
