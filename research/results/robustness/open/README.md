# Answers to the open questions A and C to N

**A camera that goes dark for minutes at a time does far more harm than one that misses the same share of vehicles at random.** With each road's camera dark 20% of the time, detector-based control lost its advantage over a fixed plan. At 40% it was much worse. Our own earlier studies modelled only random misses, so they were too optimistic about this kind of fault.

8,802 simulated runs, [planned](plan.md) before any of them apart from one labelled follow-up (504 runs). Synthetic demand on uncalibrated maps. Nothing here describes measured Kathmandu traffic. Delay is seconds per scheduled vehicle.

![Delay under detector faults, by motorcycle share and by length of a police takeover](open.png)

*a: 144 new demand draws. The dashed line is a Webster plan timed from the true expected flows (111.9 s). Intervals cover draws, so arms that overlap can still differ clearly when compared draw by draw. b: 72 schedules per point, below zero favours actuated control. c: one signal taken over from minute 15, 144 draws. Bars and bands are 95% intervals.*

## Answers

| | Question | Answer |
|---|---|---|
| **A** | How many days of counting are enough? | **One, at the error sizes measured abroad.** One-day plans were 1.43 s worse than plans from the true flows (−2.25 to 4.91). Two, three or five days gave no clear gain. Error between movements alone cost 1.15 s (−2.57 to 4.46, no evidence of harm). This does not repeat the 5.58 s loss in the [margin study](../margin/). |
| **B** | Does the leader change with real counts? | **Still open.** Needs the field count. |
| **C** | Can gridlock risk choose the controller? | **No better than the mean.** In R2, choosing by gridlock share and by mean gave the same picks, and choosing by the worst tenth was slightly worse. Gridlock itself is easy to foresee (AUC 0.99), mostly from traffic volume. Exploratory. |
| **D** | Does retuning rescue faulty detectors? | **At 40% missed, yes.** Actuated gained 31.3 s (24.0 to 39.1) and max-pressure 7.3 s (2.5 to 11.5). At 20% missed there was no gain. |
| **E** | Are outages like random misses? | **No.** At equal rates, outages added 24.2 s (actuated) and 37.2 s (max-pressure) at 20%, and 56.9 s and 126.5 s at 40%. |
| **F** | What if only motorcycles are missed? | **Less harm overall, unequal harm.** Actuated lost 7.4 s less than with random misses. Under max-pressure motorcycles waited 5.1 s longer than with perfect detection (0.3 to 8.9), while other vehicles showed no clear change (−0.9 s, −5.2 to 2.7). |
| **G** | Does counting people change the choice? | **Not overall.** Actuated led in all 10,000 sets of assumed people per vehicle and with the 2011 JICA survey values. One case of nine (balanced, 1,500 veh/h) usually switched. |
| **H** | At what motorcycle share does the leader change? | **Near 66%.** Actuated led by 2.6 s at 45%, max-pressure by 1.4 s at 75% and 5.3 s at 90%. Between 60 and 75% the gap is under 2 s. JICA's 2019 survey found a median of 69%, so Kathmandu may sit where the two are nearly tied. |
| **I** | Can a forecast set the longest green? | **No gain.** +0.29 s with perfect detectors and +0.18 s with 20% missed. |
| **J** | How long does recovery take after a police takeover? | A takeover of 5, 10 or 20 minutes added 13, 31 and 77 s of delay under actuated control and 10, 29 and 68 s under max-pressure. After 20 minutes at 2,500 veh/h the median queue took 13 to 16 minutes to return, and 44 of 288 runs never did. Max-pressure left less queue after 20 minutes (by 2.5 vehicle hours, 1.5 to 3.6). |
| **K** | Can a stopping rule carry a guarantee? | **Yes, for which controller wins more often.** False alarms were 3.9% against 47% for repeating a t-test after each draw. On shuffled R2 draws it usually stopped within 32 draws in 16 of 27 cases, at a median of 8 to 30 draws. The method is [known](https://doi.org/10.1214/23-STS894). |
| **L** | Do rankings hold on a second corridor? | **No.** See below. |
| **M** | Does a second max-pressure program agree? | **The formula does, exactly.** Given the same vehicle counts, all 7,427 decisions had identical pressures. The programs measure "within 150 m" slightly differently and chose another stage in 4% of decisions. Mean delay differed by −1.8 s (90% interval −5.5 to 1.5), so the planned 2 s equivalence was **not** shown. |
| **N** | Can motorcycles share lanes in SUMO? | **No lock-up any more, but not clean.** Counting only bodily contact as a collision passed the check on development seeds. On the nine cases 22 of 270 runs still had contacts, two of them at 1,500 veh/h. Diagnostic only, as before. |
| **O** | Can text attack a language-model controller? | **Not done.** Needs a language model and a paper of its own. |

D, E, F and I are tests fixed in advance, corrected within each question. All seven differences called clear keep their sign if every unfinished trip takes up to 300 s more.

## The second corridor

Hattisar to Putalisadak has two signals 0.9 km apart. At the planned 1,500 to 2,500 veh/h it gridlocked: about half the vehicles never finished. The planned comparison (actuated 429 s better than max-pressure) therefore describes a jam.

A follow-up at 750 to 1,250 veh/h was added after seeing that. Webster plans did best there (73.8 s with R1's settings, 94.0 s with local ones), then actuated (173 and 191 s). Max-pressure had 647 s. In one inspected run it held a single stage at Putalisadak for 95% of the time while a one-lane approach queued. Our version treats roads that leave the corridor as empty, so it cannot see that an exit is blocked. That is a likely cause and was not tested.

Two things follow. "Detector-based control beats fixed plans" is not a general result of this project. And max-pressure without a check on exits or a longest red is unsafe to recommend. The map at Putalisadak is unverified and has zero-length links, so part of this may be a map fault.

## What changes in earlier findings

* The margin study suggested that error between movements caused the loss from one-day counts, and advised counting on more days. Here that error was isolated and showed no clear cost. The advice is withdrawn.
* Retimed fixed plans were said to overtake actuated control once 20 to 30% of vehicles are missed. Over these nine cases actuated was still 18.4 s better at 20%, lost at 40% with its usual settings, and was 7.1 s better at 40% once retuned.

## Limits

* One corridor carries most results. Outages are independent between roads, last whole five-minute blocks and are not reported to the controller. A real controller that knows a camera is dark would fall back to a fixed plan, which was not tested and is the obvious next step.
* The officer is a fixed 25 s rotation. Real officers react to queues.
* Motorcycle results use lane-based traffic. N shows why that matters: sharing lanes changed two of nine leaders.
* C and K reuse tables seen before. G's ranges are assumed, and its survey values date from 2011.
* Amendments 1 (fewer schedules after a disk fault) and 2 (second corridor) are in the plan. The comparison of both max-pressure programs on the same traffic was added after the evaluation.
* Outside the lane-sharing runs and the second corridor, no run had a collision or signal violation. Every unfinished vehicle is counted.

## Files and reproduction

`python scripts/analyse_open.py` checks [summary.json](summary.json) against the run tables and needs only numpy. The commands for the runs are in the [plan](plan.md). `python scripts/run_second_corridor.py lower` and `python scripts/check_second_pressure.py` are the two later steps.
