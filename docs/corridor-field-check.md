# S6 corridor: field check and turning counts

Corridor `narayanhiti_north` (`configs/experiments/s6_corridor.yaml`), west to east:
Keshar Mahal, Durbar Marg, Narayanhiti Path/Hattisar Sadak, Sama Marg.

S9 flagged two approaches upstream of Keshar Mahal. At the approach on
`1053862210`, check whether lane index 1 is exclusively for U-turns and
whether through traffic can continue to `224839048#0` from either lane.
At `546736547`, check the lane markings for the turn into `1053862210`.
Record any queues that prevent lane changes. SUMO numbers lanes from the
right starting at zero. See the [simulated movements](../research/results/s9/wrong_lane.csv).

Nothing here is observed yet. Police reported 61 signalised intersections operating
valley-wide in mid-2026 without listing them, so each signal needs a visit.

## 1. Signal check (about 15 minutes per junction)

For each junction, at one weekday peak and once off-peak, record:

- date, time, observer
- signal lit and cycling: yes / no / flashing
- traffic police directing by hand: yes / no / sometimes
- cycle length and green time of each approach, by stopwatch, over 5 cycles
- turns that are banned by sign or barrier
- number of lanes actually used per approach, and which way each lane turns. The model ASSUMES, from
  the kerb: Durbar Marg northbound left / left / right / U-turn; Narayanhiti Path eastbound at Durbar
  Marg straight / right; Narayanhiti Path westbound at Hattisar left / straight

Then set `field_status` in `s6_corridor.yaml` to `operating` or `not_operating`, with the date
in a comment. A signal overridden by police all peak counts as `not_operating` for a controller
comparison, and that should be reported, not hidden.

If two or more junctions are not operating, the experiment still works as a what-if study, but
the paper must not describe the corridor as currently signal-controlled.

## 2. Turning counts

Follow the protocol in `docs/PLAN.md` ("Manual turning-count protocol"). Start with Keshar Mahal
and Durbar Marg, because the published study covers both.

## What the published study gives us

Bajracharya and Dhungel (2023) report cycles of 115 s (Keshar Mahal, 5 phases) and 116 s (Durbar
Marg, 3 phases). They do not report phase splits or turning counts. The cycles may have changed
since, so use them only as a starting value and label them `published`, not `observed`.
