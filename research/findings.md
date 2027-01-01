# What KTDT has found, and what it can still find

1 January 2027. Every controller result here comes from simulation with synthetic demand on an uncalibrated four-junction map. None of them describes measured Kathmandu delay. Delay is seconds per scheduled vehicle. "Actuated" gives green while vehicles keep arriving. "Max-pressure" gives green to the heaviest queue difference.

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

### Tests that did not work, kept on record

- A learned controller (DQN) did no better than a simple fixed-margin rule.
- Closing an upstream gate on a five-minute forecast saved 3.61 s in the first sample and −0.22 s on new pairs. Stopped.
- Motorcycle-only detector misses gave −1.25 s with an interval of −19.8 to 19.5 s. Too noisy to conclude anything.
- Lane sharing by motorcycles (SUMO sublane) locked up twice.
- The lane and volume survey was worth about 0.42 s, close to nothing, at equal weights.

## Still to find

Ordered by expected value for the paper. "Ready" needs only computing time.

| # | Question | Why it matters | Needs |
|---|---|---|---|
| A | How much extra traffic should a timing plan assume, given how wrong real counts are? | Explains finding 18 and turns it into a rule. Practice manuals disagree on average or 90th-percentile volumes. | **Ready. Running now as the [margin study](results/robustness/margin/plan.md)** |
| B | Does the best controller change once the demand matches real turning counts? | The main gap in the paper. Without it there is no claim about Kathmandu. | 3-hour count, then calibration |
| C | Which demand features make one draw gridlock? Can the probability of gridlock choose the controller better than the mean? | Finding 7 rests on one draw. | Ready |
| D | Do findings 10 and 15 survive if each controller is retuned for the detectors it really has? | Current settings assume perfect detection. A reviewer will ask. | Ready |
| E | Do clustered detector failures, false calls and delays behave like independent misses? | Real cameras fail in bursts and by lane. | Ready |
| F | Are motorcycles missed more often, and does that bias service? | Finding from the pilot is too noisy. | More runs, later labelled video |
| G | Does weighting by people instead of vehicles change the choice? | Motorcycles carry fewer people than buses. | Occupancy survey |
| H | At what motorcycle share does the leader change? | Two points exist (45% and 69%). A curve is needed. | Ready |
| I | Can a short forecast set the longest green of an actuated signal? | Combines the two best ideas so far. | Ready |
| J | How long does the corridor take to recover after a police officer takes over, by duration and demand? | Common in Kathmandu and little studied. | Ready, then observation |
| K | Can a stopping rule carry a statistical guarantee on new demand? | Would turn finding 6 into a method. | Theory, then runs |
| L | Do the rankings hold on a second Kathmandu corridor and more foreign networks? | One corridor is weak evidence. | Your approval |
| M | Does an independent max-pressure implementation agree (R5)? | Guards against a coding error. | Your approval |
| N | Can lane sharing by motorcycles be simulated without lock-up? | Needed for realistic discharge (finding 13). | Method work |
| O | Does text seen by a language-model traffic controller let an attacker change the signal? | Joins KTDT and the agent-security project. Simulation only. | Separate paper |

B decides how strong the paper can become. C, D and E are the best next computing jobs after A.
