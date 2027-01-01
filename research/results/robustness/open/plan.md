# Plan for the open questions A to N

Frozen on 1 January 2027, before any schedule or run of this study exists. The letters are those of [findings.md](../../../findings.md). All demand is synthetic. Nothing here is calibrated to Kathmandu counts.

**Not answerable by computing.** B needs real turning counts ([protocol](../information/fieldwork.md)). O needs a language-model controller and is a separate paper. F, G and J can only be answered here for the model. Real miss rates, people per vehicle and officer behaviour still need field data.

## Common design

Same corridor, network, routes, classes, SUMO 1.29.0, one-second step, 300 s waiting timeout, [600, 2400) s cohort counted to 3,600 s, medium uncertainty tier and nine cases (three patterns, 1,500, 2,000 and 2,500 veh/h) as the [planning-factor study](../margin/plan.md). Controllers use the R1 settings unless stated.

* **Development schedules:** 9 cases x 8 new draws x 1 schedule (72).
* **Evaluation schedules:** 9 cases x 16 new draws x 2 schedules (288). Every evaluation arm runs on the same 288.
* **Unit of analysis:** the draw (144), averaging its two schedules. Case-balanced mean difference, 95% interval from 10,000 bootstrap resamples of draws within case, two-sided sign-flip test over draws.
* **Multiplicity:** Holm within each question's primary tests, at 0.05. A difference is called useful only if it is also at least 2 s. Everything else is descriptive.
* All outcomes are published. No draw is added, no grid changed and nothing retuned after the evaluation table exists.

## Questions

| | Arms or data | Primary test |
|---|---|---|
| **A** Days of counting | Webster plans from the true flow, from only the shared count error, from only the per-movement error, and from the mean of 1, 2, 3 or 5 counted days. Errors use the spreads measured in UTD19 (0.053 shared, 0.135 own) and are assumed independent between days. | Own error only minus truth. Shared error only minus truth. |
| **C** Gridlock | Existing R2 tables, no new run. A run is gridlocked when 5% or more of its cohort never finishes. Choose between actuated and max-pressure per case by lowest mean, lowest gridlock share, or lowest mean of the worst 10%, on one block of 16 draws, and judge on the other, both ways. Predict gridlock from the draw's volume, pattern, motorcycle share and demand distance by logistic regression, tested on the other block. | None. These tables have been seen, so this is exploratory. |
| **D** Retuning | At 20% and 40% random misses: actuated longest green 60, 120, 180 s by gap 4, 5, 6, 8 s, and max-pressure interval 10, 15, 20, 30, 45 s. Lowest development mean is kept. | Retuned minus usual settings, four tests. |
| **E** Outages | A road's detector is dark for whole five-minute blocks, each with probability 20% or 40%, independent between roads and blocks. Compared with the same rate of random misses. Neither controller is told. False calls and delays are not modelled. | Outage minus random misses, four tests. |
| **F** Motorcycle misses | Only motorcycles are missed, at a rate that hides 20% of all vehicles on average (all of them if a schedule has fewer), against 20% random. | Motorcycle misses minus random, two tests. Secondary: delay of motorcycles and of others. |
| **G** People | The evaluation arms actuated, max-pressure and Webster with true flow, reweighted by people per vehicle. 10,000 draws from assumed ranges: motorcycle 1.0 to 1.8, car 1.2 to 3, tempo 4 to 11, bus 15 to 50, truck 1 to 2. | None. Report how often the leader changes. |
| **H** Motorcycle share | Shares 15, 30, 45, 60, 75 and 90%, other classes scaled, nominal pattern, 16 new schedules per case and share. Actuated and max-pressure. | None. Report the gap at each share with intervals over schedules, and where its sign changes. |
| **I** Forecast greens | Each actuated stage may stay green for at most f times the Webster green for a one-day count, capped at 180 s. f from 1, 1.5, 2, 3 by lowest development mean. With perfect detection and with 20% random misses. | Forecast greens minus the usual 180 s, two tests. |
| **J** Officer | At Hattisar a fixed 25 s rotation replaces the controller from 900 s for 5, 10 or 20 minutes. First schedule of each draw (144). Recovery is the first minute after handback with a queue within 5% or two vehicles of the same run without an officer. | Extra queue in the 15 minutes after handback, actuated minus max-pressure, three tests. |
| **K** Stopping rule | See below. Simulated nulls and a replay of R2. | False-alarm rate at most 5% under the null. |
| **L** Second corridor | Hattisar to Putalisadak: two signals 0.9 km apart, network copied unchanged. Fixed time, Webster, actuated and max-pressure, with R1's settings and with settings tuned on 4 development seeds. 12 new seeds per case. Cologne (one and eight signals) and Ingolstadt were tested before. | Actuated minus max-pressure with local settings, interval over seeds within case. |
| **M** Second implementation | Max-pressure written again. It shares stages, clearance and the minimum green with the first version, and no calculation. One author wrote both, so this guards against slips and not against a shared misreading. | Equivalence: the 90% interval of the mean difference lies within 2 s. |
| **N** Lane sharing | Width copy of R3f, motorcycles free to share lanes, three settings in order: 0.5 s step, 0.5 s step counting only bodily contact as a collision, 1 s step with the same rule. Development seeds 541 to 546. Same validity rule as before, with that definition of a collision. Nine cases only if one passes. | Validity only. If all fail, this stops for good in SUMO 1.29.0. |

**L, how the corridor was chosen.** Thirteen chains of two to four mapped signals were checked for a path in both directions with no other signal on it and three legs at every junction. Hattisar to Putalisadak, a residential chain near Chhetrapati and one carriageway pair on the ring road passed. The second is on minor streets and the third splits each junction between two controllers, so neither was used.

**K, the rule.** Draws arrive one at a time. For two controllers the sign of the delay difference is bet on with a fixed mixture of stakes 0.2, 0.4, 0.6 and 0.8 on each side. Under the null that either controller is as likely to win a draw, the wealth is a non-negative martingale, so by Ville's inequality the chance that it ever reaches 20 is at most 5%, whenever one stops. This is a known method ([Ramdas and others 2023](https://doi.org/10.1214/23-STS894)). What is tested is how many demand draws it needs here. It is compared with repeating a t-test after every draw. The guarantee needs independent draws and covers the chance of winning, not the mean delay. R2's draws are Latin hypercubes and are replayed in random order, so the replay shows sample sizes and proves nothing about error rates.

## Commands

```
python scripts/run_open.py develop
python scripts/run_open.py choose
python scripts/run_open.py evaluate
python scripts/run_open.py mix
python scripts/run_open.py officer
python scripts/build_s6_subnet.py --config configs/experiments/putalisadak_subnet.yaml
python scripts/run_second_corridor.py tune
python scripts/run_second_corridor.py confirm
python scripts/build_width_copy.py
python scripts/run_sharing_third.py
python scripts/analyse_open.py --write
```

About 15,000 runs. A few jobs may run first to measure speed and to check the code. They write no table. Before this plan was committed, the code was tried on separate schedules (seeds 289001 to 289018). Moving a vehicle between its normal and hidden type changed no result when the detectors could see both. The calculations for C and K use R2 tables and simulated nulls only, and their output was seen before this commit.

## Amendment 1, before any table existed

1 January 2027, 20:15 in Kathmandu. The laptop's compute disk failed a few minutes into the development batch. No table was written and no delay was read. The work moved to a cloud machine with two processors. All 26 evaluation arms gave the same delay to 0.001 s on both machines for one trial schedule. To stay within four hours:

* Development uses 4 draws per case instead of 8 (36 schedules).
* Evaluation uses the first of the two schedules of each draw (144 schedules). The unit stays the draw, so the number of units is unchanged and each is noisier.
* H uses 8 schedules per case and share instead of 16. L tunes on 2 seeds and confirms on 8.

One input for G was found after the plan and before any run. A 2011 roadside survey reports people per vehicle in Kathmandu: motorcycle 1.1, tempo 7.8, car 1.9, taxi 2.0, light truck 1.8, heavy truck 1.9 ([JICA 2012, Table 6.2.2](https://openjicareport.jica.go.jp/pdf/12082459_02.pdf)). The report matches bus trips with about 15 people per bus, and counted 4 to 33 by bus type at two terminals. G is also reported at these values, with buses at 4, 15 and 33. The assumed ranges stay as planned.

## Amendment 2, after the results of L

1 January 2027, 23:40 in Kathmandu. L as planned gridlocked. Even at 1,500 veh/h about half the cohort never finished, so its comparison describes a jammed network. Three single runs showed mean delays of 16, 19 and 381 s at 500, 1,000 and 1,500 veh/h, with the jam starting at an unsignalled junction (1805063008) beside a one-lane road. The planned result is published as it fell. The same comparison is repeated on 8 new seeds at 750, 1,000 and 1,250 veh/h with both sets of settings. This follow-up was chosen after seeing the first result and is exploratory.
