# What KTDT has found, and what it can still find

2 January 2027. Every controller result here comes from simulation with synthetic demand on an uncalibrated four-junction map. None of them describes measured Kathmandu delay. Delay is seconds per scheduled vehicle. "Actuated" gives green while vehicles keep arriving. "Max-pressure" gives green to the heaviest queue difference.

## Established

### Choosing a controller

| # | Finding | Runs | Source |
|---|---|---:|---|
| 1 | The best controller depends on demand. Max-pressure led all 9 conditions up to 2,000 veh/h, actuated led at 3,000. | 900 | [S8](results/s8/) |
| 2 | Settings matter as much as the family. After every family was retuned, actuated beat max-pressure in 5 of 6 preregistered tests and the leader changed in 5 of 15 conditions. | 8,454 | [R1](results/robustness/r1/) |
| 3 | The controller that wins most often is not always the safest choice. Max-pressure won 146 of 288 high-uncertainty draws, yet its worst-case mean regret was 45.2 s against 13.2 s for actuated. | 10,368 | [R2](results/robustness/r2/) |
| 4 | Plain average delay usually picks the same controller as minimax regret (17 of 18 training blocks). Regret improves on counting wins. It has not been shown to improve on the average. | reuse | [review](paper/review/mean_control.csv) |
| 5 | An exact test tells whether unfinished trips could change the chosen controller, for bounded and unbounded extra delay. It certified 42 of 81 choices where separate best and worst cases certified 40. | proof, 843 | [paper](paper/draft.pdf) |
| 6 | Running every open trip to the end is often unnecessary in hindsight (54 of 843 jobs were enough), but the rule did not save work on fresh schedules. It used all 213 and abstained. | 720 | [prospective](results/robustness/prospective/) |
| 7 | One demand draw can reverse the choice when the simulator's 300 s teleport rule is off. | 2,304 | [challenge](results/robustness/challenge/) |
| 8 | On Cologne8 actuated won 47 of 48 draws and every decision rule agreed. | 576 | [clearance](results/robustness/clearance/) |
| 9 | A lower mean delay can hurt more people. Max-pressure gave lower delay to 50.35% of motorcycles although actuated had the lower mean for motorcycles. | reuse | [classes](paper/review/classes.md) |

### Sensing, road width and motorcycles

| # | Finding | Source |
|---|---|---|
| 10 | If detectors miss the same vehicles for both controllers, 10% missed changes 2 leaders, 20% changes 4 and 40% changes 9. Actuated stays the low-regret choice at 10% and loses that place at 20%. | [missed vehicles](results/robustness/r2_missed/) |
| 11 | A motorcycle share of 69% instead of 45% moves the gap towards max-pressure by 3.21 s and 4.36 s. No switch of the leader was confirmed. | [mix](results/robustness/mix_confirmation/) |
| 12 | A 0.5 s simulation step cuts delay by 9 to 47% with one change of leader. Assumed lane width (3.0 or 3.5 m) changes two. | [R3](results/robustness/r3/) |
| 13 | Modelled junction discharge is 0.49 to 1.53 times published Kathmandu values, so absolute delay cannot be trusted yet. | [R3](results/robustness/r3/) |

### What information is worth

| # | Finding | Source |
|---|---|---|
| 14 | Retiming a fixed plan to each demand draw saves 11.76 s. Actuated control with working detectors is still 25 to 27 s better. | [information](results/robustness/information/) |
| 15 | Retimed fixed plans overtake actuated control once 20 to 30% of vehicles are missed (30 to 40% if the volume is also wrong by 30%). No such crossing appeared at two German junctions. | [information](results/robustness/information/) |
| 16 | Fully repairing detectors tied or beat retiming in all 72 cells. A ten-point repair can lose to retiming at 40% missed. | [partial repair](results/robustness/information/partial.md) |
| 17 | Knowing the miss rate is worth 11 to 17 s if it could be anywhere from 0 to 50%, and nothing if it is known to be below 20%. | [timing](results/robustness/information/timing.md) |
| 18 | Planning for 30% too little traffic costs 14.92 s more than planning for 30% too much. | [signed errors](results/robustness/information/signed.md) |
| 19 | On 15 UTD19 cities the last quarter hour predicts the next one better on average than a time-of-day profile. | [UTD19](results/robustness/information/utd19.md) |
| 20 | Delay climbs steeply when a plan assumes too little traffic and is nearly flat when it assumes too much. This explains finding 18. | [margin](results/robustness/margin/) |
| 21 | In 12 European cities a one-day weekday count was off by 5% for the whole city and 13.5% for a single detector (median city spread), far below the 30% errors used earlier. | [margin](results/robustness/margin/) |
| 22 | Plans timed from such a count were 5.58 s worse than plans from the true flows. Finding 23 did not repeat this. | [margin](results/robustness/margin/) |

### Added on 2 January 2027 ([all answers](results/robustness/open/), 8,802 runs)

| # | Finding |
|---|---|
| 23 | One weekday of counting was enough at the error sizes measured abroad. One-day plans were 1.43 s worse than plans from the true flows (−2.25 to 4.91), and more days gave no clear gain. |
| 24 | **Cameras that go dark for five-minute blocks do far more harm than random misses.** At 20% they add 24 s (actuated) and 37 s (max-pressure). At 40% they add 57 and 126 s. |
| 25 | With 40% of vehicles missed, retuning gains 31 s for actuated and 7 s for max-pressure. At 20% it gains nothing. |
| 26 | Missing only motorcycles does less overall harm than random misses under actuated control (by 7.4 s), but the motorcycles bear more of it. |
| 27 | **The leader changes near 66% motorcycles.** JICA's surveyed median for Kathmandu is 69%, so the two best controllers may be nearly tied there. |
| 28 | Weighting delay by people per vehicle, including 2011 Kathmandu survey values, keeps actuated in front overall. |
| 29 | A police takeover of 5, 10 or 20 minutes adds about 10 to 13, 30 and 68 to 77 s of delay. Recovery after 20 minutes in heavy traffic takes a median of 13 to 16 minutes. |
| 30 | **Rankings do not carry over to a second Kathmandu corridor.** Fixed Webster plans led there and max-pressure jammed. Part of this may be a map fault. |
| 31 | A second max-pressure program gives identical pressures for identical counts (7,427 of 7,427 decisions). |
| 32 | A betting rule keeps false alarms at 3.9% when results are checked after every draw. Repeating a t-test gives 47%. |

### Tests that did not work, kept on record

- Setting the longest green from a forecast changed delay by +0.29 s. No gain.
- Choosing a controller by gridlock risk made the same choices as the mean.
- A third attempt at lane sharing no longer locks up, but vehicles still touch in 22 of 270 runs.
- The planned 2 s equivalence of the two max-pressure programs was not shown (−1.8 s, −5.5 to 1.5).

- Padding a one-day count by 30% changed delay by −0.69 s (95% interval −2.92 to 1.60). The preregistered gain of 2 s was not met.
- A learned controller (DQN) did no better than a simple fixed-margin rule.
- Closing an upstream gate on a five-minute forecast saved 3.61 s in the first sample and −0.22 s on new pairs. Stopped.
- Motorcycle-only detector misses gave −1.25 s with an interval of −19.8 to 19.5 s. Too noisy to conclude anything.
- Lane sharing by motorcycles (SUMO sublane) locked up twice.
- The lane and volume survey was worth about 0.42 s, close to nothing, at equal weights.

## Still to find

Every question on the earlier list that computing can answer now has an answer. What is left:

| | Question | Needs |
|---|---|---|
| **B** | Does the best controller change once demand matches real turning counts? **This decides how strong the paper can be.** | A 3-hour count at Narayanhiti, then calibration |
| **B2** | What is the motorcycle share on this corridor today? Finding 27 makes this the most useful single number to measure. | The same count, split by class |
| **F2** | How often do real cameras miss motorcycles, and for how long do they go dark? | Labelled local video |
| **G2** | How many people are in each vehicle today? | Roadside survey (last one 2011) |
| **J2** | What do officers actually do, and for how long? | Observation |
| **L2** | Is the Putalisadak map right? | Site visit |
| **P** | Does falling back to a fixed plan when a camera goes dark remove the loss in finding 24? | Computing. **Best next run** |
| **Q** | Does max-pressure still fail at Putalisadak if it checks for a blocked exit or limits the longest red? | Computing |
| **O** | Can text attack a language-model traffic controller? | A language model and a separate paper |
