# When can the signal act on a warning?

**Can the action change?** The [programme audit](timing.md) separates errors in total volume from the combined effect of changing volume and turning shares. Knowing the miss rate improved the held-out choice over a hypothetical range of 0–50%. Restricting it to 0–20% gave no improvement. No local distribution of miss rates was estimated.

**Two-map comparison updated after replay.** Two actuated runs on the imagery variant reported a phase without a controlling detector at Sama Marg. The [replay record](../../../paper/review/replays.csv) changes the interpretation of the two-map calculations. They compare combined configurations, including detector coverage and tuning. The mapped-only gate experiment retains its original stopping decision.

[Decision study supplement](../../../paper/information.pdf) · [Evidence ledger](../../../paper/information_claims.csv) · [Full comparison](README.md) · [Earlier follow-up](follow.md)

[Partial detector repair](partial.md) reduced missed detections by ten percentage points in a separate analysis of the existing simulations. Repair led in 40 of 60 held-out comparisons, timing in 19 and one tied. Unfinished trips can change these rankings.

**Stop the five-minute gate in its current form.** The first working version looked promising at +3.61 seconds saved per vehicle. A single exceptional run drove the result. On the remaining 162 pairs the average saving was −0.22 seconds, below the two-second screen. All Kathmandu demand is synthetic. These are post hoc diagnostics on existing demand files.

## The original gate could never act

The [pilot](probes.csv) found zero qualifying events in six untreated traces. There was a second problem. A stage was allowed only when no protected or permissive green led into any warned exit. At Hattisar, stage A sends southern movements into both corridor exits and stage B sends through traffic into both. Neither can close even one exit. Enumerating all [eight nonempty combinations](gate_options.csv) of outgoing corridor links subject to warnings at the four junctions gave zero available stages in every case under the max-pressure programs. The pilot therefore provides no estimate of a useful warning's effect.

## One correction, followed by an unchanged rule

At the controller's normal decision instants, examine the untreated replay exactly 300 seconds ahead through second 3300. A vehicle travelling below 0.1 m/s within 7.5 m of the start of a receiving edge marks that exit. This is a storage proxy. It need not indicate a continuous queue spanning the link. After intervention the realized future may differ from the untreated trace.

For each existing stage sum the controller's movement weight times the current count destined for a marked exit. Choose the minimum score, keeping the normal pressure choice on ties. This reduces a proxy for potential inflow. It cannot guarantee fewer realized entries. Keep the same signal, existing clearance and minimum-green rules, demand, seeds and objective. Each comparison includes **all pairs**, including those with no warning. Do not condition the primary estimate on taking an action.

| Medium tier at 2,500 veh/h | [First corrected sample](limited_gate.csv) | [Frozen rule check](gate_confirm.csv) |
|---|---:|---:|
| Draws, two replicates per pattern | 1–4 | 5–31 |
| Pairs | 24 | 162 |
| Untreated runs with a blockage marker | 6 | 31 |
| Decision instants with warnings | 26 | 280 |
| Decisions changed | 13 | 207 |
| Pairs with at least one change | 3 | 25 |
| Improved / worse / unchanged delay | 1 / 2 / 21 | 12 / 12 / 138 |
| Mean delay saved, seconds per vehicle | +3.61 | −0.22 |
| Descriptive 95% interval | [−2.07, +12.91] | [−4.27, +4.27] |
| Mean after omitting the largest benefit | −1.08 | −1.59 |
| Pairs free of teleports, mean saving | 12, −1.06 | 75, +0.58 |
| Teleports, baseline → gate | 41 → 37 | 303 → 313 |
| Still travelling, baseline → gate | 792 → 802 | 3,476 → 3,834 |

On the frozen-rule check a further 1,758 versus 1,893 trips never entered. [Total incomplete](../../../paper/review/completion.csv) rose from 5,234 to 5,727 out of 199,701 scheduled trips per arm. Weighting by cohort gives −0.78 s saved.

Saving is baseline minus gated delay. We resampled draws 5,000 times within each of three patterns, keeping both replicates together. The best first-sample pair saved 111.59 s/vehicle. The omission and teleport diagnostics select different populations. The frozen rule check excludes draw 0 and the first corrected sample. Those routes had been used in R2, so this is a held-out intervention check within one simulation design. The stopping decision uses the mean. The interval includes both meaningful benefits and losses. No noisy-gate tuning or external efficacy claim follows.

In the [native RESCO exposure check](resco_coverage.csv) we kept shipped programs and routes on **cologne3** and **ingolstadt7**, using the first simulated hour and seeds 601–606. We inspected seconds 301–3600 for vehicles satisfying the same edge-entry criterion with a different controlled junction ahead. The count is seconds with at least one warning anywhere. Cologne had zero in all six runs. Ingolstadt had 461–930 per run. The measure is exposure, with no intervention or drainage period. These multi-signal networks differ from the two single-signal comparison sites in Figure 1.

## Did a vehicle actually wait on red?

[Instrumented runs](service.csv) reproduced every original column of all 120 max-pressure records in [follow.csv](follow.csv). These are repeated observations of the same simulations. Count every vehicle, including those hidden from the controller, on an immediate approach within 150 m of Hattisar as its next signal. Observe seconds 601–2400 inclusive. This window can include vehicles outside the scheduled departure cohort.

A spell follows a vehicle at less than 0.1 m/s with red on the same controlled connection for consecutive one-second observations. Movement, loss of visibility, a connection change or any non-red state ends a spell. We separate the common turn and group the remaining movements by their one serving stage, including permissive green. Endpoints truncate spells. A single vehicle can contribute several.

| Exposure under max-pressure | Southern spells reaching 120 s | East–west spells reaching 120 s |
|---|---:|---:|
| Fully detected | 81 | 0 |
| Random loss | 77 | 0 |
| Motorcycle-only loss | 114 | 0 |
| Motorcycle loss with weighting | 72 | 0 |

See the [manuscript review](../../../paper/review/) for the model-selection, exposure and weighting checks. The 120-second cutoff is descriptive. For motorcycle-only minus random loss, the change in the longest continuous stopped-on-red spell per run was +13.54 seconds [−8.17, +33.79] for southern movements and +0.21 [−2.17, +2.67] for east–west movements. Use the same resampling method as above. Long southern waits also occur with perfect detection. The comparison cannot establish starvation caused by the mask. Independent class labels are needed.

## How much is a lane-model label worth?

[Joint results](joint.csv) match five families across R2 and R3m on tier, pattern, volume, draw, replicate, seed, route hash and cohort. Both networks retain their own tuning. This matters because an operator without a map might also lack the settings optimized for that map. Treat the calculation as conditional on those settings. It compares family choices only.

Compute the finite-state value in the [main note](README.md) for the lane model label, reported volume band and their joint report. Fit separately within each of 27 cases with equal weight per draw and independent, assumed map weights. Integrate both signs of each error. Report the mean of the 27 savings, keeping both models and replicates of each draw in the same test fold. A zero-support report falls back to the training default. A positive fitted value need not generalize.

| Imagery weight | Held-out map | Held-out exact band | Held-out both |
|---|---:|---:|---:|
| 25% | 0.71 | 0.53 | 0.99 |
| 50% | 0.34 | −0.14 | 0.42 |
| 75% | 0.17 | −0.22 | 0.06 |

These are seconds per vehicle. The earlier +0.46 band result conditioned on the original network alone. A detector repair changes the control stream. Its value under missed detection on the imagery network was never observed. Do not combine these figures into a purchasing recommendation.

## Reproduction

Run from the repository root. The first four commands require matching SUMO 1.29.0, cached R2 inputs and the pinned RESCO checkout as in the [main note](README.md). The rest use the committed tables and project Python dependencies.

~~~powershell
python scripts/audit_service.py --workers 6
python scripts/audit_gate.py --workers 6
python scripts/audit_gate.py --confirm --workers 8
python scripts/coverage_resco.py "../KTDT Research Data/RESCO"
python scripts/joint_information.py --check
python scripts/review_information.py
python -m pytest tests/test_robustness/test_service_and_joint.py
~~~

The ledger check regenerates the grid, paired sensitivity summaries, takeover summary and joint analysis in memory. It checks the intervention pairs against the reference tables and hashes the listed sources. It does not repeat raw-data collection, certify the simulator or substitute for independent manuscript review.
