# Methodological and manuscript review

**31 December 2026 · Reviewed revision [3d65500](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/commit/3d65500) · Major revision before submission**

[Revised main paper](../draft.pdf) · [Decision supplement](../information.pdf) · [Author checks](../author_review.md)

**The strongest contribution is a decision test for incomplete simulation runs.** Under specified bounds on outstanding costs, can any single completion of the recorded trips change the controller selected by maximum case-mean regret? The revised paper answers that question on a fixed set of schedules. A claim of a preferred controller for Kathmandu, a guaranteed computational saving on future runs or a purchasing priority for a city would exceed the evidence.

This is an internal AI-assisted review. Separate reviewers inspected the mathematics, information study and prior work. Independent implementations checked the tables using the same project data. No new field data, independently generated networks, human referee reports or second-machine replications entered this review. The software checks cannot validate the model assumptions.

## Main paper

| Question | Evidence and action |
|---|---|
| Is the comparison mathematically valid? | Yes, conditional on independent intervals for draw costs. The joint construction attains the upper bound for the difference, even when the two controllers have different worst cases. The audit matched all 144 original pairwise gaps within the six-decimal reporting precision. Small exhaustive examples also agree. |
| Does the common completion matter? | In [81 comparisons at positive caps](separation.csv) the exact method certified 42 choices and separate worst and best bounds certified 40. The two additional decisions were medium uncertainty at 10% misses, pooled, 1,200 s, and high at 20%, second block, 300 s. The 27 zero-cap rows are checks. Panels and caps overlap. |
| Is regret generally better than average delay? | [The rules agreed 17 times in 18](mean_control.csv). For the sole different choice, testing on block two gave regrets of 37.90 s for the mean-delay choice and 22.13 s for the regret choice. Reversing the split erased that choice difference. The gains against win frequency do not demonstrate superiority over average delay. |
| Does the main paired result require symmetry of magnitudes? | [Two-sided sign tests](signs.csv) on matched R1 seeds retained five of six Holm-adjusted rejections, assuming independent signs within a case under the equal-probability null. Centre-bound at 2,500 veh/h gave 0.1153. Signed ranks, signs and intervals for the mean address different questions. |
| Is early stopping guaranteed? | No. The original 123 of 843 was a retrospective batch result. On the [fresh study](../../results/robustness/prospective/), the rule applied prospectively spent 213 of 213 and abstained. No positive pooled certificate was issued in that study. |
| Did the analysis identify a minimum? | [Individual-job replay](disclosure.md) proves a hindsight minimum of 54 jobs on each original pooled panel. Sorting jobs by first-hour incomplete fraction used 55 and 54 respectively. The result concerns job count for this criterion and these records. It gives no guarantee about parallel time or future data. |
| Can further follow-up be futile? | In a separate post hoc replay on the fresh schedules, one still-open run at the two-hour limit for each family made all five candidates ineligible after five queries. This certifies impossibility under the remaining budget and uncapped cost rule. It does not supply a winner. Deferral also increased work on one block. |
| Do the results transfer? | Cologne8 agreed after local tuning, different jam detection and perturbation of one hour of traffic. All three decision rules agreed. This provides little discrimination between rules. On the original network, removing the waiting timeout and changing the pressure interval exposed a reversal sensitive to one draw. |

### Proof and interpretation

For any candidate case, the regret difference for that case cancels the common draw minimum. Set the candidate high and every rival low there. Elsewhere set the particular rival low and all competitors high. This preserves the shared minimum where needed and minimises the competing case regrets elsewhere. Taking the largest over cases yields equation (1). Coupled residual restrictions, such as a single physical trajectory for all controllers, can prevent this construction. The upper bound remains conservative on a subset, but sharpness and the interpretation of a positive gap can fail.

For unbounded residuals, any open candidate has unbounded adverse regret by increasing its open cost alone. A complete candidate guarantees a finite complete alternative per draw. Clipping open costs at the larger of their recorded value and the cheapest complete alternative leaves the draw minimum unchanged and cannot increase a rival's regret. This gives the finite calculation in Section 5.12. A negative gap guarantees uniqueness. A zero gap may admit a tie. No part of this argument assigns probabilities to missing outcomes.

Points near zero deserve special caution. With input means rounded to milliseconds, the conservative pairwise gap allowance is 0.002 s. The draft now reports the first original tie at about 750 s. On the fresh grid the adjacent whole-second signs near 55,101 s fall inside that allowance. Wider checks at 55,090 and 55,111 s have stable signs. Neither is an estimate of real clearance time.

## KTDT recommendations and stopping decisions

The research brief prioritises the choice between a forecast, fewer missed detections and a lane survey. The [decision supplement](../information.pdf) should remain separate from the main claim. It evaluates several different decisions in seconds per scheduled vehicle. Common units do not make them a common investment comparison.

| Requested test | Review verdict |
|---|---|
| Forecast error and missed vehicles | The simulation covers 0, 10, 20 and 30% volume perturbations and loss targets from 0 to 50% in ten-point steps. The zero crossing in operating delay moves from 20–30% loss at zero imposed error to 30–40% at 30% error. The line joins tested means. It is not a price or procurement threshold. |
| Forecast input | The reported 11.76 s pairs nominal design flows with draw-specific flows and therefore changes movement shares and volume together. Only the perturbation of a given informed design isolates a volume-error effect. The three-band report is a separate family-choice experiment. |
| Matched volume errors | We [filled in both signs](../../results/robustness/information/signed.md) for 216 schedules after inspecting the initial grid. Across those routes, the lower input cost 14.92 s more on average. It won on 43 of 72 north–south schedules. Both comparisons with unperturbed timing can reverse under a 1,200 s residual cap. These observations do not support deliberately biased forecasts. |
| Detector repair | [Matched held-out calculations](../../results/robustness/information/partial.md) hold scoring constant. Full repair led timing in all 60 positive-loss cells in both blocks. At a ten-point reduction, the pooled scores favoured repair in 40, timing in 19 and tied in one. Three block signs reversed. The ten-point scenario is exploratory. |
| Survey information | Recalculation matched 324 joint information rows. At equal map weights and exact volume bands, the combined gain changed from 0.42 to 0.24 s when the split and training size changed. Configuration-specific settings and a missing controlling detector at Sama Marg prevent identification of a pure survey value. |
| Two external demand files | Cologne1 and Ingolstadt1 reused each site's own trips, with a different timing mechanism. Across all ten equal seed partitions per site no training half selected forecast timing. Seed changes also change masks and perturbation signs. The brief's consistent-winner screen ends the general crossover claim. |
| Motorcycle misses | The comparison at matched 10% loss was too imprecise to establish either equality or an operational benefit of reweighting. Red spells diagnose service patterns. They are not independent people. Keep the camera-bias claim open. |
| Officer takeover | The pilot and paired overrides evaluated a specified simulated handback. Intervention frequency, duration and observed recovery remain unknown. Both zero-event and event periods are important for future fieldwork. |
| Five-minute inflow warning | After correction, the rule saved −0.22 s/vehicle over the remaining 162 pairs, below the two-second screen. Stop this version. Its warning uses an untreated trace, so it cannot upper-bound every future-aware controller. |
| External and local data | UTD19 measures detector flow elsewhere. Xuancheng provides reconstructed departures. Published local studies and traffic composition inform stress cases. None establishes the required joint turn counts, co-timed signal operation or class-specific misses for the simulated approaches. |

## Prior work and novelty

The review searched by traffic decision, unfinished outcomes, conflicting forecast evidence and related questions in simulation selection and information acquisition. Forward searches through OpenAlex included Fan, Megow, Agarwal, Long, Zhou and the drone prediction preprint. Indexed citation records are incomplete. This is a targeted comparison rather than an exhaustive priority search.

| Closest work | What it establishes | What the present test changes |
|---|---|---|
| [Nguyen et al., §S7-F](https://arxiv.org/pdf/2611.27435#page=30) and [FHWA guidance](https://ops.fhwa.dot.gov/publications/fhwahop08054/sect6.htm) | Incomplete and never-entered trips can bias comparisons. Sensitivity checks and longer simulations are established practice. | Keep a fixed scheduled cohort and evaluate all allowed residual assignments for a specific ranking. |
| [Cui et al.](https://doi.org/10.1016/j.trb.2023.102876) | Signal and admission decisions interact under finite queues. | Counting the same scheduled population includes uninserted vehicles. The one-hour advantage in elapsed time shrank from 11.78 to 7.35 seconds when only arrivals were retained. Admission was fixed by the simulator. |
| [Tan et al., §5.5](https://doi.org/10.1016/j.trb.2025.103387) | A pressure-control experiment examines outcomes for connected and unconnected vehicles. | The [type audit](classes.md) matches synthetic vehicles rather than connectivity groups. Actuation led on mean recorded delay for all five types. Pressure gave lower delay to slightly more than half of motorcycles, cars and tempos. Every type had unresolved costs. |
| [Liu et al.](https://doi.org/10.1109/TITS.2025.3544223) | Controller training can constrain maximum lane waiting time. | Our [elapsed-time check](horizon.md) tests the distribution of whole journeys. On 12 schedules both the strict win count and 95th percentile favoured pressure despite actuation's lower mean. This is a different outcome from maximum lane wait. |
| [Jia et al.](https://doi.org/10.1016/j.trb.2025.103161) | Partial connectivity motivates modelling uncertainty in arrival rates. | Giving the analyst the [imposed detector loss](../../results/robustness/information/timing.md) before selection saved 10.88–17.06 s per vehicle against a constant family choice with nominal Webster available on the broad range. Restricting losses to 0–20% gave zero. Neither assumed range estimates local connectivity. |
| [Fan, Hong and Zhang](https://doi.org/10.1287/mnsc.2018.3213) | Sequential simulation selection under uncertain input distributions targets a probability of correct selection. | KTDT controls the effect of unobserved tails on this sample. It has no statistical guarantee over future demand. |
| [Agarwal and Zhang](https://proceedings.mlr.press/v178/agarwal22b.html) | Robust regret compares performance with the best achievable for each distribution. | The traffic reference changes at the draw level before taking the maximum over case averages. |
| [Megow and Schlöter](https://doi.org/10.1007/978-3-031-32726-1_23) | Queries can reveal uncertain values to identify a minimum-sum set. | A follow-up can itself leave unfinished trips. Query order remains heuristic for the nested traffic criterion. |
| [Manski](https://doi.org/10.1016/j.jeconom.2006.06.006), [Greco et al.](https://doi.org/10.1016/j.ejor.2007.08.013) and [Boutilier et al.](https://ijcai.org/proceedings/2005/19) | Missing outcomes, choice across compatible models and regret-guided elicitation have prior foundations. | The scoped result is the explicit common-completion calculation for this controller comparison. |
| [Long et al.](https://arxiv.org/abs/2610.06992) | Better forecasts can fail to help when the action interface cannot use the information. | KTDT separates a band report, retiming and an inflow gate. The tests do not estimate local predictive accuracy. |
| [Zhou et al.](https://doi.org/10.1016/j.trc.2026.105983) | Cycle-level probabilistic forecasts use detection and timing data and feed a stochastic control problem. | KTDT perturbs synthetic design inputs and tests resulting choices. It does not reproduce that forecasting architecture. |
| [Prediction with mobile sensing](https://arxiv.org/abs/2609.39637) | Predicted jams can support earlier action in a different traffic model. | Earlier intervention, jam duration and mobile sensing differ from signal timing under vehicle-level invisibility. Neither result refutes the other. |

## Recommendation for the author

1. Lead with the bounded and uncapped comparison, the 17-of-18 agreement with mean delay, and the prospective abstention. Keep individual-job results explicitly exploratory. A fresh test would be needed for a claim that the new query order usually saves work.
2. Ask an external transport researcher to check the objective, comparison fairness, signal logic, missing-trip assumptions and family of alternatives. An independent analyst should reconstruct at least one matched pair on a second machine. The archived checks recompute from recorded outcomes.
3. Verify rights, authorship, funding, competing interests, AI use and figures against the [journal guide](https://www.sciencedirect.com/journal/transportation-research-part-c-emerging-technologies/publish/guide-for-authors). Recheck preprints for peer-reviewed versions. Human approval and journal submission remain outstanding.
4. Retain the simulation-only scope until independent calibration and validation exist. A three-hour pilot can test the approach convention, observation quality and feasibility. It cannot alone validate the corridor. No field data are needed to check the algebra in this paper.

## Audit commands

Run from the repository or author review archive with Python 3.11+ and NumPy. The tests additionally use pytest.

~~~text
python scripts/referee_bounds.py
python scripts/review_disclosure.py
python scripts/review_horizon.py
python scripts/review_classes.py
python scripts/review_timing.py
python scripts/review_signed_volume.py
python scripts/review_information.py
python scripts/analyse_prospective.py
python scripts/analyse_challenge.py
python scripts/analyse_clearance.py
python -m pytest -q tests/test_robustness/test_referee_bounds.py tests/test_robustness/test_disclosure.py tests/test_robustness/test_partial_repair.py
~~~

These checks do not use private data or require a simulation licence. See the [audit details](disclosure.md), [earlier review](critical_review.md) and [research limitations](../author_review.md).
