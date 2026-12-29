# KTDT manuscript decision and reproducible review

**Follow-up to this review.** The [clearance and transfer study](../../results/robustness/clearance/) addresses priorities 1 and 2 below. It tests an eight-signal external network in the same software and extends incomplete runs from the original high tier. The numerical tipping-cap and stage-use audits are post hoc. The original assessment below describes the evidence available before that follow-up. Independent replication by another team and author verification remain outstanding.

**Original recommendation — major revision before submission.** Circulate the [working manuscript](../draft.pdf) for independent transport and statistical review. Its strongest contribution is a way to check whether selecting one controller across several traffic cases depends on unobserved delay at the end of a simulation. The Kathmandu application demonstrates the calculation. The corridor remains uncalibrated, and the new analysis uses the existing draws.

This internal review examines [revision 4769e44](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/tree/4769e44d9bea9b343fe225c541ad8eeb70ad6a45) and supersedes the earlier interpretation of block stability and imagery. The original simulations, registered comparisons, historical ledgers and stopping decisions are intact. Changes in interpretation and the new calculations below are post hoc. This document records an AI-assisted review, without independent peer approval.

## What is at stake for a reviewer

| Question | Finding | Consequence for the paper |
|---|---|---|
| Was regret compared fairly with winning? | The earlier draft compared a threshold for one case with a choice across nine. A 15/16 winner misses the Wilson screen even when its identity never changes. | Withdraw the blanket claim that regret is more stable. Compare the same five options for the same nine cases on both blocks. |
| Does the high-demand headline apply to the controller family? | The final search had 40 actuated settings and six pressure intervals. Both selected settings changed under two of six leave-one-seed-out checks. | Interpret the five adjusted rejections as results for selected implementations. They do not establish superiority under equal tuning budgets. |
| Could uncompleted trips matter? | Under one admissible assignment with an extra 1,200 s at most per incomplete trip, high-uncertainty regret at zero imposed loss can reach 47.09 s for actuation against 28.25 s for pressure. | Report an exact sensitivity bound on recorded costs. There is no empirical distribution of remaining time and no claim about the probability of this outcome. |
| Was the alternative map fully actuated? | Both imagery actuation replays reported a missing controlling detector at Sama Marg. The original collision and clearance screens did not check detector coverage. | Retain R3m and the two-map information values as diagnostics. Withdraw evidence of clean geometry transfer. |
| Did the fleet test confirm a change of leader? | Both paired changes were positive. Each pattern failed one of two required endpoint signs. | Retain a relative shift only. A failure to confirm a switch does not demonstrate equivalence. |
| Do the external data establish local value? | The two RESCO schedules are single junctions with assigned fleets. The forecast and officer studies concern different interventions. | Keep the [supplement](../information.pdf) separate. No investment ordering, detector threshold, field accuracy or safety claim follows. |

## Contribution and prior work

The [Transportation Research Part C guide](https://www.sciencedirect.com/science/journal/0968090X/publish/guide-for-authors) puts weight on innovation, practical usefulness and the clarity of the transportation argument. The paper fits traffic operations. Its principal editorial risk is that the apparent contribution reduces to another ranking on one synthetic corridor. A demanding reader should be able to apply equation (1) to a different simulator's run means and completion counts.

* Robust timing under fluctuating flows is established in [Yin (2008)](https://doi.org/10.1016/j.trb.2008.03.005) and [Shirke et al. (2022)](https://ira.lib.polyu.edu.hk/handle/10397/92558). [Aissi et al. (2009)](https://doi.org/10.1016/j.ejor.2008.09.012) survey minimax regret under interval and discrete uncertainty. We claim no priority for regret, interval models or robust timing.
* [Aharoni (preprint)](https://arxiv.org/abs/2609.38280) studies green-limit sensitivity. [Tan (preprint)](https://arxiv.org/abs/2610.32280) studies load-dependent decision intervals. [Tan, Hu and Wang (preprint)](https://arxiv.org/abs/2610.32290) score the pressure lost through phase selection. KTDT measures delay from committing to a family before demand is revealed. A single fixed interval is a limited pressure comparator.
* [FHWA guidance on residual congestion](https://ops.fhwa.dot.gov/trafficanalysistools/tat_vol3/sect6.htm) motivates extending simulations until queues clear. The analysis below addresses what the stored outcomes alone can establish when clearance has not been observed. It cannot replace that experiment.
* The [earlier search](../../literature_review/search_2026-12-22.md) and this targeted update do not establish first publication. A second reader should search transportation and operations research indexes for interval dominance of regret rules, partial identification under censored trips and residual queue corrections. Verify the local primary sources, preprint versions and bibliographic details before submission.

## R12 — tuning and noncompletion

The [development check](tuning.csv) recomputes all 87 settings on 54 runs each. Omitting seed 504 or 506 selects 120 s maximum green and a 4 s gap instead of 180 s and 5 s. Omitting 502 or 503 selects the 20 s pressure interval instead of 30 s. Removing the highest development load changes both families' settings. This conditions on the final grid. Replaying the adaptive expansion itself would require unevaluated settings.

The [paired confirmation table](intervals.csv) holds actuation fixed while changing only the pressure interval. At 2,000 veh/h the actuation-minus-pressure gap moves from positive to negative in all three patterns. Both arms finish every trip there. At 3,000 veh/h, 634 versus 2,555 of 90,109 scheduled records per arm were incomplete with the selected settings. The original six exact signed-rank tests and Holm family remain unchanged. Percentile intervals concern the mean. Rejection of a symmetry null is not itself a test of mean delay.

## R13 — compare the same choice

[All pooled scores](pooled.csv) and [both held-out directions](held_out.csv) use one choice across nine cases for each tier and imposed miss rate. Each draw averages two run means. Within-draw ties share a win, and all tied rule choices are retained. Select on 16 draws per case, score on the other 16 and reverse. Each block has 144 draws. The blocked comparison is exploratory since the original outcomes had already been seen.

At high uncertainty with zero imposed loss, pressure won 73 draws in each block and actuation won 70. Choosing pressure increased held-out mean delay by 11.74 s in one direction and 6.51 s in the other. Pressure also had higher maximum case-mean regret in both. Under low uncertainty with 20% loss, actuation won more often but incurred more regret in both. Neither the vehicle mix nor the case weights describe a measured distribution of future traffic.

Win frequency selected the same family in eight of nine scenarios. Mean delay did so in eight, and minimax regret in nine. These are descriptive counts. The nine reuse seeds and latent draws. The two Latin hypercube blocks cannot establish a population stability ordering. Moreover, at medium uncertainty with 20% loss both blocks separately selected actuation by regret even though their pooled maximum favours pressure by 0.34 s.

## R14 — bounded residual delay

Equation (1) on page 10 accounts for a moving best-in-draw reference and different worst cases. For each family and draw, add at most the cap times the mean of the two run-level incomplete fractions. This respects equal run weights even when run populations differ. The resulting box allows arbitrary variation across cases, draws and arms. Physical queue interactions may narrow that set. Rounding of input means to milliseconds is inherited.

The [144 comparisons](residual.csv) cover nine scenarios, four rivals and four caps. For every pair, the script evaluates one common panel attaining the reported worst difference. In its named case the original choice takes the upper cost and its rivals take lower costs. In every other case the challenger takes its lower cost and other families take upper costs. The two scores in each row come from that same panel. Comparing separate worst and best arm scores could exaggerate the achievable difference.

| Maximum extra delay per incomplete trip | Scenarios retaining the unique baseline choice, out of nine |
|---|---:|
| Zero | 9 |
| Five minutes | 7 |
| Twenty minutes | 5 |
| One hour | 2 |

A negative maximum over all four rivals protects the recorded choice under the assumed cap. Positive values admit a reversal. They do not establish that extending the simulation will reverse the choice. The caps were selected after seeing the data and are unrelated to statistical confidence. A five-minute cap on additional trip cost is a different operation from disabling SUMO's 300 s teleport timeout.

## R15 — replay correction

[Seven matched pairs](replays.csv) reproduced the recorded metrics on this host using SUMO 1.29.0. They were selected to inspect configurations, without random sampling of failures. The [SUMO documentation](https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html) describes how movement permissions restrict which detectors can extend a phase. The script records signal ID and zero-based program phase index.

* The mapped actuation replays covered the 45% primary mix on seed 92101 and a low-tier R2 draw on seed 601 at 0%, 10% and 20% imposed misses. None reported a missing controlling detector. This does not prove full sensor coverage.
* The imagery variant reported signal 296319783, phase 9, in both the nominal seed 511 and the low-tier seed 601 actuation replay. The signal is Sama Marg. Do not infer the count of warnings in all 8,640 original runs from these two checks.
* The separate-turn R3k replay reported the same phase plus Keshar Mahal phase 6 and Durbar Marg phase 9. The fleet study had already flagged all 96 actuated R3k runs. These are two distinct geometries. No timing parameter, map or detector setting was repaired retrospectively.

## Priority before submission

1. **Test the decision on independent traffic.** Freeze the rules, a practically meaningful loss margin, all candidate configurations and the stopping rule before drawing new cases. Replicate on another multi-junction network with all five arms, verified detector coverage and an independent tuning set. Retain paired routes. Include the shorter pressure interval and a load-responsive comparator. Report the result even if the methods agree.
2. **Check the bound against observed tails.** On new congested runs save a checkpoint at the one-hour horizon. Stop new arrivals by a declared rule, track the original cohort to clearance or a declared censoring limit, and record residual cost by trip. Report remaining censoring and compare actual decisions with the cap curves. Do not infer a physical cap from timeout or observation length.
3. **For a Kathmandu recommendation**, verify approach directions, marked and usable lanes, permitted turns, phase sequences and detector eligibility. Use the [Narayanhiti pilot](../../data_collection_protocol/narayanhiti.md) to check feasibility. Reserve separate periods or days for validation after calibration. A single peak observation cannot support city-wide deployment.
4. **Obtain independent review and author approval.** Ask a transport modeller to challenge the pressure and actuator implementations and a statistician to check equation (1), weighting and the limits of the two-block design. Verify the [author checklist](../author_review.md). A field campaign is unnecessary for the algebraic identity. It is essential to any claim of measured local performance.

## Reproduction

From the repository or the author archive, run the following with Python 3.11+ and NumPy. The last line also needs pytest.

~~~powershell
python scripts/review_selection.py
python scripts/review_decisions.py
python scripts/review_robustness.py
python scripts/analyse_mix_confirmation.py --check
python -m pytest -q tests/test_robustness/test_review_selection.py
~~~

The new selection check verifies [12 input digests](selection_inputs.json) and 298 records. Its tests include exhaustive evaluation of 4,096 corners on each of three small cost panels, checks of ties and held-out isolation, input corruption tests and a comparison with the earlier [risk table](risk.csv). The earlier [306-row review](README.md) remains separately reproducible.

The simulation check needs the full checkout, matched local inputs and the pinned SUMO environment. Prepare the [fleet study](../../results/robustness/mix_confirmation/README.md), R1 demands, low-tier R2 routes, and network copies with `python scripts/build_capacity_copy.py --apart` and `python scripts/build_capacity_copy.py --imagery` in a replication checkout. Run `python scripts/replay_review.py` to compare replays without changing recorded results. The underlying R2 missed-detection hash identifies the original unmasked route file. The actuator applies the loss mask to a temporary copy. The pressure logic filters the same vehicle identities at observation time.

The archive omits local simulator caches, third-party raw inputs and private records. The XML check and replays use the study machine. External reproduction and independent scientific verification remain open.
