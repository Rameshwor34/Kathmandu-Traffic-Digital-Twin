# R2. Does the controller ranking survive uncertain demand?

[Review of ties and block stability](../../../paper/review/) · [Tie-aware table](../../../paper/review/leaders.csv)

All three low-tier cases passing the pooled rule won 15/16 in one block and 16/16 in the other. None met the rule in both blocks. The historical leader table returns the first maximum in a frequency tie. The reviewed table preserves all co-leaders.

**A robust leader disappears as demand uncertainty grows, but actuated control stays a
low-regret choice.** All three tiers of the design are complete.

| Demand uncertainty | Volume CV | Cases with a robust leader | Largest mean regret, actuated | Largest, max-pressure | Largest, Webster (nominal plan) |
|---|---:|---:|---:|---:|---:|
| Low | 0.10 | 3 of 9 | 5.9 s | 21.8 s | 107.9 s |
| Medium | 0.20 | 0 of 9 | 6.1 s | 39.3 s | 127.2 s |
| High | 0.30 | 0 of 9 | 13.2 s | 45.2 s | 115.9 s |

The three robust cases are max-pressure at 1,500 veh/h (balanced and toward centre) and actuated
at 2,500 veh/h (north-south). Each was best in 31 of 32 draws. The largest regrets fall in
different cases for different controllers.

All demand and all priors are synthetic assumptions. No observed counts were used.
[Protocol](../../../methodology/robustness.md). Each tier has 3,456 runs: 9 cases, 32 demand
draws, 2 seeds, 6 arms. None of the 10,368 runs failed or was dropped. The tables below
describe the medium tier unless they say otherwise.

## Leaders (Webster planned on the nominal case)

"Robust" needs a Wilson lower bound of at least 0.80 on the probability of being best.

| Pattern | Vehicles/h | Leader | Best in draws | Wilson lower | Robust | Leader's mean regret (s) |
|---|---:|---|---:|---:|---|---:|
| Balanced | 1,500 | max-pressure | 81% | 0.65 | no | 0.4 |
| Balanced | 2,000 | actuated | 56% | 0.39 | no | 1.6 |
| Balanced | 2,500 | actuated | 75% | 0.58 | no | 3.1 |
| North-south | 1,500 | max-pressure | 59% | 0.42 | no | 1.2 |
| North-south | 2,000 | actuated | 81% | 0.65 | no | 0.5 |
| North-south | 2,500 | actuated | 88% | 0.72 | no | 4.9 |
| Toward centre | 1,500 | max-pressure | 94% | 0.7985 | no | 0.1 |
| Toward centre | 2,000 | actuated and max-pressure tied | 50% | 0.34 | no | 2.4 |
| Toward centre | 2,500 | actuated | 72% | 0.55 | no | 5.5 |

Toward centre at 1,500 veh/h missed the bar narrowly, with 30 of 32 draws. The eight unique leaders remained the same in both blocks. The ninth case tied 8–8 in each. "Not robust" partly reflects 32 draws: it
says the evidence is short of the bar, not that the leader is wrong.

## Low tier (volume CV 0.10)

| Pattern | Vehicles/h | Leader | Best in draws | Robust | Actuated regret (s) | Max-pressure regret (s) |
|---|---:|---|---:|---|---:|---:|
| Balanced | 1,500 | max-pressure | 97% | yes | 2.9 | 0.0 |
| Balanced | 2,000 | actuated | 75% | no | 0.4 | 3.7 |
| Balanced | 2,500 | actuated | 91% | no | 0.2 | 21.8 |
| North-south | 1,500 | max-pressure | 63% | no | 1.0 | 0.7 |
| North-south | 2,000 | actuated | 84% | no | 0.2 | 4.7 |
| North-south | 2,500 | actuated | 97% | yes | 0.0 | 19.4 |
| Toward centre | 1,500 | max-pressure | 97% | yes | 5.9 | 0.1 |
| Toward centre | 2,000 | max-pressure | 59% | no | 2.6 | 2.6 |
| Toward centre | 2,500 | actuated | 88% | no | 0.7 | 18.9 |

Planning Webster on the nominal case cost at most 11.7 s on average, and four of nine intervals
exclude zero. The tier had 2,864 measured teleports, 71,469 unfinished and 31,358 never-inserted
trips, with no collisions or signal violations.

One prepare step was interrupted and overlapped a second one. That partial folder was
discarded. All 288 draws were then generated twice, and every route file and flow
table matched before any low-tier run.

## High tier (volume CV 0.30)

Another 3,456 runs, none failed. No leader was robust in any case.

| Pattern | Vehicles/h | Leader | Best in draws | Actuated regret (s) | Max-pressure regret (s) |
|---|---:|---|---:|---:|---:|
| Balanced | 1,500 | max-pressure | 75% | 4.0 | 1.4 |
| Balanced | 2,000 | actuated | 56% | 2.3 | 15.0 |
| Balanced | 2,500 | actuated | 63% | 10.3 | 22.8 |
| North-south | 1,500 | max-pressure | 53% | 1.7 | 1.9 |
| North-south | 2,000 | actuated | 63% | 4.8 | 15.8 |
| North-south | 2,500 | actuated | 75% | 13.2 | 15.3 |
| Toward centre | 1,500 | max-pressure | 91% | 6.4 | 0.5 |
| Toward centre | 2,000 | max-pressure | 63% | 4.3 | 21.3 |
| Toward centre | 2,500 | actuated | 63% | 10.1 | 45.2 |

**The most frequent winner can be the worse choice.** Toward centre at 2,000 veh/h,
max-pressure was best in 63% of draws, yet its mean regret was 21.3 s against 4.3 s for
actuated. Its 90th percentile was 95.0 s against 11.0 s. It wins often by a little and
sometimes loses by a lot. North-south at 1,500 veh/h has nearly equal regrets, and its leader
differs between the two halves of the draws, so do not generalise from that case.

Planning Webster on the wrong demand cost 8.9 to 45.2 s on average, and eight of nine intervals
exclude zero. The high tier had 6,391 measured teleports, 117,738 unfinished and
89,323 never-inserted trips, with no collisions or signal violations.

## Cost of the wrong choice

Mean regret in seconds against the best of the five arms in each draw:

| Always choose | 1,500 veh/h | 2,000 veh/h | 2,500 veh/h |
|---|---:|---:|---:|
| Actuated | 1.7 to 6.1 | 0.5 to 2.4 | 3.1 to 5.5 |
| Max-pressure | 0.1 to 1.2 | 7.5 to 9.8 | 28.8 to 39.3 |
| Webster, nominal plan | 13.7 to 26.8 | 22.1 to 46.4 | 32.8 to 127.2 |

Ranges span the three patterns. Max-pressure's risk is in the tail: its 90th-percentile regret
at 2,500 veh/h was 82 to 171 s, against 0.3 to 8.4 s for actuated. The best of several noisy
means is biased low, so these regrets are inflated. The split-seed version for actuated is
between −3.9 and 5.9 s ([all arms](arms.csv)).

## Planning on the wrong demand

Webster planned on the nominal case, minus Webster given the realised draw's expected flows:

| Pattern | 1,500 veh/h | 2,000 veh/h | 2,500 veh/h |
|---|---:|---:|---:|
| Balanced | 14.5 (5.0 to 27.0) | 3.0 (−2.6 to 7.9) | 1.1 (−7.2 to 8.5) |
| North-south | 13.0 (4.8 to 24.8) | 14.7 (6.2 to 24.6) | 28.5 (15.3 to 41.8) |
| Toward centre | 3.1 (0.2 to 6.8) | 6.6 (1.0 to 14.9) | 2.7 (−11.2 to 14.1) |

Mean seconds with 95% intervals from resampling whole draws, not adjusted across cases. Six of
nine exclude zero. Correct flows did not make Webster the leader in any case.

## What drives it

- Total volume matters more than the O-D pattern for max-pressure. The rank correlation of its
  regret with the volume ratio was 0.42 to 0.79. With O-D divergence it was −0.36 to 0.30.
- Demand draws explained 39% to 94% of the variance in actuated minus max-pressure. The rest
  came from simulation seeds ([variance split](variance.csv)).

## Accounting and limits

- 0 signal violations and 0 collisions. 4,109 measured teleports, 90,976 unfinished and 54,212
  never-inserted trips. Load grew above 1.25 in 970 runs, where delay depends on the horizon.
- The priors are judgements, not measurements. R4 would replace them with field counts.
- Detection is perfect for actuated and max-pressure, and motorcycles keep to lanes.

## Files

Runs ([low](runs_low.csv), [medium](runs_medium.csv), [high](runs_high.csv)) · draws ([low](draws_low.csv), [medium](draws_medium.csv), [high](draws_high.csv)) · [leaders](leaders.csv) · [arms](arms.csv) ·
[pairs](pairs.csv) · [information](information.csv) · [distance](distance.csv)

`python scripts/analyse_r2.py` rebuilds every table without SUMO and compares it.
