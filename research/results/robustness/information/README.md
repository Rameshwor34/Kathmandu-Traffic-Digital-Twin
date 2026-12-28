# When does knowing demand change the signal decision?

[Working supplement](../../../paper/information.pdf) · [Map uncertainty, stopped-on-red waits and the corrected gate](decision_audit.md) · [Evidence ledger](../../../paper/information_claims.csv)

On this four-junction simulation, a forecast can improve a timed plan substantially while still leaving it slower than a working actuated signal. This distinction matters for deciding what to measure next. All Kathmandu demand here is synthetic. No field effectiveness or financial return is estimated.

## Reproducing the starting point

Mean informed Webster delay minus actuated delay in seconds per vehicle, using the original [R2](../r2/) and [missed detections](../r2_missed/) tables. Positive values favor actuation. Each cell gives equal weight to nine demand cases, each with 32 demand draws and two paired replicates.

| Demand uncertainty | All detected | 10% missed | 20% missed |
|---|---:|---:|---:|
| Low | 24.862 | 20.368 | 12.704 |
| Medium | 27.028 | 23.845 | 13.264 |
| High | 25.879 | 24.286 | 12.017 |

## What could extra information buy?

For state s, controller c, probability p and observation channel P(x|s), the value in delay saved is

    min_c sum_s p(s) J(s,c) − sum_x min_c sum_s p(s) P(x|s) J(s,c).

[Information estimates](information.csv) use perfect revelation within each case. The five actions are fixed, coordinated, nominal Webster, actuated and max-pressure. Giving equal prior mass to the original and [satellite lane model](../r3_regret/) saves 0.49 s/vehicle on average across 27 cases, at most 2.98. These weights are assumptions. Revealing one of the 32 equally likely demand draws saves 2.72 on average in this in-sample calculation. Choosing a minimum on just two replicates can overstate that benefit. Directly retiming nominal Webster using the draw's expected movement flows saves 11.76 on average. That comparison holds the controller family fixed.

A coarser forecast reports a volume ratio below 0.9, from 0.9 to below 1.1, or at least 1.1. Give both signs of the stated relative error equal probability. Fit the best controller per observed band on three folds and score on the fourth, rotating by draw index modulo four. Both replicates stay together. Average held-out gains at 0, 10, 20 and 30% error are 0.46, 0.18, 0.03 and −0.20 seconds. A rule learned from finite data can lose to the constant choice.

## Full 32-draw comparison

[Interactive comparison](https://rameshwor34.github.io/Kathmandu-Traffic-Digital-Twin/#information) · [Grid](surface_32.csv) · [Sensitivity](sensitivity.csv) · [Low](runs_low_32.csv) · [Medium](runs_medium_32.csv) · [High](runs_high_32.csv)

![Timed minus actuated delay by volume error and detection loss](surface_32.png)

The 15,552 runs include the pilot. Each Kathmandu cell uses 576 pairs. With perfect volume information the mean delay gap changes sign between 20 and 30% missed in every tier. At 30% forecast error it changes between 30 and 40%. At 30% loss with perfect volume information the timed plan leads by 1.32, 2.73 and 7.05 seconds respectively. The first two intervals include zero. At 50% loss, adding perfect timing saves 2.17, 9.69 and 23.42 seconds versus 27.03, 36.72 and 49.30 for repair under the shared choice below. Repair ties or beats the timing upgrade across this grid.

SUMO reports 18,290 teleports, 169,169 unfinished and 95,062 never-inserted records, six collision counts across three runs, zero signal violations and zero short all-red events. Excluding pairs affected by collisions changes zero of 72 signs. Excluding pairs with teleports changes six, and requiring full completion changes one. Each exclusion changes the sample. At 30% loss in low uncertainty, removing teleport pairs changes a 1.32-second timing lead to a 0.30-second actuation lead. Treat the line as a simulation result only.

## Earlier two-draw pilot

[Paired results and intervals](surface_2.csv) · [Low](runs_low_2.csv) · [Medium](runs_medium_2.csv) · [High](runs_high_2.csv)

![Five panels showing the timed plan winning only at high miss rates in the Kathmandu pilot. Actuation wins in both external panels.](surface_2.png)

The 972 additional runs cover draws 0 and 1 only. Each Kathmandu cell has 36 matched outcomes. We add 30, 40 and 50% random detector loss to both detector controllers and feed Webster a common volume error of ±10, 20 or 30%, alternating the sign by replicate and draw. The design-sample movement shares remain fixed. Zero error uses the draw's expected flow, without knowledge of realized vehicle times. Crossing the two axes reuses arms because each controller sees only one disturbance.

The black line interpolates equal mean delay between tested cells. Color scales vary by panel. For zero forecast error the sign flips between 10 and 20% in low uncertainty and 20 and 30% in medium and high. At low uncertainty and 20% missed the pilot gap is −0.014 with a paired bootstrap interval of −8.19 to +8.24. The full starting table gives +12.704 here. **Do not use the pilot line as a deployment threshold.** Intervals are 2.5th and 97.5th percentiles of 2,000 resamples of draws within each case, retaining replicate pairs, or paired seeds externally. With two draws the intervals capture little of the possible variation.

For the 32-draw comparison, [weighting by scheduled vehicles](../../../paper/review/weighting.csv) reverses two signs. Even at zero imposed error and 30% target loss, timing has lower delay in only 5, 5 and 6 of the nine cases by tier. Complete restoration dominates mechanically whenever fully detected actuation has lower mean delay than forecast timing. These cells are dependent.

The option columns give both upgrades the same starting choice, the cheaper mean delay of nominal timing and impaired actuation. Add either forecast timing or repaired actuation and allow the original choice to remain. Subtract each new minimum from the starting delay. At 50% missed and zero forecast error the low-tier savings are 1.67 versus 25.08. Repair weakly dominates throughout the pilot. Within-arm gains have different baselines and cannot answer that investment question alone. These are gross scenario comparisons before costs, with no fitted sensor channel.

The additional runs log 1,136 SUMO teleports, 11,300 unfinished and 10,886 never-inserted vehicle records across repeated scenarios. There are zero recorded collisions, signal violations or short all-red events. Congestion and simulation artifacts warrant checking completion and tail delay before interpreting the means.

## Does the result travel?

[132 replays](resco.csv) use [RESCO](https://github.com/Pi-Star-Lab/RESCO/tree/f1ed9a174f8de41fc9d8689373b836bc882570dc) one-hour trips and seeds 601–606. Cologne and Ingolstadt keep all 2,015 and 1,716 trips respectively, including 4 and 171 bypasses excluded from split estimation. Delay here is SUMO time loss plus departure delay. Every trip finished. We compare custom 90-second splits with SUMO actuation. Alternating stage-count errors change relative shares because common scaling cancels in proportional splits. This differs from the Kathmandu stress. Identical nominal and informed splits reuse nominal outcomes in analysis. Both raw Cologne repeats remain available to audit replay noise.

Actuation wins all 48 external grid cells. At 50% missed, repair saves 0.17 and 0.78 s/vehicle respectively. Adding timing never improves the shared baseline externally. **Stop the general crossover claim** under the two-second and consistent-winner screen. Neither city validates Kathmandu demand.

## Three smaller tests

**[Follow-up on 24 additional seeds](follow.md)** covers 312 simulations, randomized takeovers and gaps between green phases. The pilot below is retained for comparison.

[Probe records](probes.csv) cover six paired seeds at 2,500 veh/h, medium uncertainty, draw 0. Treat all three as diagnostics. There were 227 teleports.

* **Motorcycles.** Hide the same rounded 10% of vehicles randomly or exclusively among motorcycles. Relative to complete max-pressure sensing, delay changes by +6.07 and −2.43 s/vehicle. Inverse inclusion weighting gives −2.22. At junction 31151322 the two main greens average 289.5/1265.3 seconds under random loss and 308/1232 under motorcycle loss in the 1,800-second window. Both retain service in every run. Exclude the clearance state rrrGrrrrrr. Check actual class-specific detection with independently labelled, permitted short observations before estimating bias.
* **Officer intervention.** A 25-second green surrogate takes over from second 900 through 1499. Recovery starts at the first full minute after handoff whose mean queue is no more than the matched control plus the larger of two vehicles and 5%. Five of 30 overrides remain censored by second 2400. Immediate recovery on this metric can coexist with accumulated delay. Observe two junctions for an hour each before fitting start and duration distributions.
* **Upstream gate.** The six pilot traces had no qualifying events. The stage audit also found the original gate had no feasible action. A [corrected inflow limit](decision_audit.md) initially saved 3.61 s/vehicle but lost 0.22 on 162 further pairs. Stop this rule under the two-second screen.

[Matched follow-up](matched.csv) repeats the motorcycle comparison with the same rounded 10% loss both across all scheduled vehicles and within departures from second 600 to before 2400. The initial masks matched the total only. Reweight separately inside and outside the window. Across six seeds the mean changes are +5.53 seconds for random loss, +2.83 for motorcycle loss and −2.36 with correction. The motorcycle versus random difference changes sign across seeds. These 24 runs include 42 teleports.

## Local evidence

[Field plan](fieldwork.md) · [Keshar Mahal study](https://zenodo.org/records/5113130) · [Nepali et al.](https://doi.org/10.46610/JOCCE.2024.v010i01.003)

The historical Keshar Mahal count reports 12,869 vehicles from 17:00 to 18:00, including 6,922 motorcycles. It cannot determine corridor boundary demand. See the [published count comparison](fieldwork.md) for the time overlap and unresolved approach labels in Nepali et al.

## Real detector observations

[UTD19 audit and benchmark](utd19.md) covers the verified ETH release. Repeating the previous quarter hour gave lower average error than the adjusted time-of-day profile. UTD19 detector quality flags cannot measure individual missed vehicles.

## A separate departure forecasting check

[Daily audit](daily.csv) · [Held-out scores](forecast.json) · [Xuancheng data](https://doi.org/10.6084/m9.figshare.29925824) · [Data paper](https://doi.org/10.1038/s41597-026-06892-2)

All 30 daily files matched publisher checksums. April 9 duplicates April 8 byte for byte. After removing the duplicate and 51 out-of-day records, 10,024,481 departures remain. Train the minute profile on April 1–14 excluding the duplicate, reserve 15–18 for validation and 19–23 for calibration, then test 24–30 with no tuning. From 01:00 onward, predict each next non-overlapping 15 minutes by adding one quarter of the preceding hour's observed minus expected volume to the profile, floored at zero. Mean absolute error falls from 511.48 to 268.32 trips per window, improving on all seven test days.

These are reconstructed citywide departures. [Long et al.](https://arxiv.org/abs/2610.06992) motivate checking when upstream observations become available and which actions can change. A controller needs arrival timestamps at its boundary. [Zhou et al.](https://doi.org/10.1016/j.trc.2026.105983) condition flow distributions on upstream discharge and signals. Testing that approach requires cycle-level observations and held-out calibration. The simple profile check establishes neither signal benefits nor a replication of those studies.

## Reproduction from repository root

Use Python 3.11+, project dependencies, matplotlib and SUMO 1.29.0. Analysis and regression tests use committed tables. For simulation use matching libsumo, the original R1/R2 network inputs and a clean pinned RESCO checkout. The PowerShell launcher expects a local .venv with SUMO and optionally .ktdt_cache/simlib for matching bindings. Keep raw inputs outside Git.

~~~powershell
python scripts/analyse_information.py --draws 32
python scripts/check_information.py
python scripts/analyse_information.py --draws 2
python -m pytest tests/test_robustness/test_information.py
./scripts/run_information_study.ps1 -Workers 7 -Draws 32
python scripts/probe_information.py --workers 3
python scripts/probe_information.py --matched
python scripts/run_resco_information.py "../KTDT Research Data/RESCO"
python scripts/audit_xuancheng.py "../KTDT Research Data"
~~~

The last command expects Figshare metadata in figshare.json and the original daily files under Xuancheng/. It writes local aggregates under audit/. Only the aggregate files are included here. The 32-draw launcher creates separate run and surface files. Review completion and rerun the sign and artifact checks before replacing pilot findings.
