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
unfinished. The comparison must check completion alongside teleport counts.
Keep the 300 s teleport threshold, routes, signals and clearance rules fixed.
