# How much does motorcycle share change controller choice?

**Exploratory simulation, uncalibrated.** The lowest mean delay switched from actuated control to max-pressure in three of nine cases. Two switches at 2,000 vehicles/hour survived the checks below. The third at 2,500 was fragile. Retain the original study as reported. This is a post-review sensitivity analysis.

## Why change the mix?

[JICA's Kathmandu Valley survey, Appendix 4, Figure 4.3, printed pages A4-16–17](https://openjicareport.jica.go.jp/pdf/12345476_02.pdf#page=48) reports rounded motorcycle shares for nine sites. The labels read 69, 68, 74, 72, 70, 68, 68, 69 and 71 percent in figure order. Their unweighted median is 69%. The junctions and time windows differ from today's Narayanhiti corridor. Intersection passage shares are only a proxy for a boundary arrival mix. Neither the chart nor Table 4.1 supplies the raw quarter-hour turns needed for local calibration. The latter distinguishes observed passenger-car units from extrapolated daily estimates. Source PDF SHA-256 `ba33c9e2697ec8a0e745d4b4f82837b91f4b91ccf23cb958e69e03c82ee14f86`.

## Matched design

* Start from the [R1 confirmation](../r1/confirmation.csv) global settings for five controllers, three patterns, three levels and ten seeds (511–520). Verify the original 90 route hashes. Keep network, trip IDs, routes, departure times, controller parameters, Webster design flows and simulation seeds fixed.
* Retain every motorcycle. Convert each remaining vehicle to a motorcycle with probability (0.69 − 0.45)/(1 − 0.45) via deterministic demand-ID and vehicle-ID sampling. This preserves the relative non-motorcycle composition in expectation. It tests only one allocation of the change. The assigned shares across 179,421 scheduled trips were 80,409/179,421 and 123,590/179,421. No lane sharing, controller retuning or rule changes were introduced.
* Compare the original 450 global runs with 450 new SUMO runs. Give every seed equal weight. The endpoint is mean delay in seconds per vehicle. Report descriptive comparisons without a threshold for statistical significance. Reusing confirmation seeds after seeing the original analysis precludes a fresh independent confirmation claim.

| Case with changed leader | Actuated minus pressure, original (s) | Higher motorcycle share (s) | Pressure wins out of 10, higher share | Higher-share range leaving one seed out (s) |
|---|---:|---:|---:|---:|
| Balanced 2,000 | −0.822 | +1.642 | 7 | +1.108 to +2.240 |
| Centre-bound 2,000 | −1.219 | +4.785 | 9 | +4.344 to +5.365 |
| Centre-bound 2,500 | −0.685 | +1.200 | 4 | −1.390 to +2.269 |

Positive values favour max-pressure. At 2,000 the direction of both switches also persists after dropping seeds with SUMO teleports in either of the two compared controllers within each mix. At 2,500 only four pairs per mix survive that screen, and **both signs reverse**. The retained seeds can differ by mix. This subset is selected on outcomes and cannot replace the primary comparison.

No collisions, short clearance violations or signal violations were counted in either set. Across five controllers there were 472 versus 288 teleports, 10,623 versus 8,753 unfinished and 4,453 versus 1,965 uninserted cohort records. Actuated and max-pressure alone had zero unfinished or uninserted records. This does not validate the motorcycle dynamics or imply a policy recommendation.

[Case means](cases.csv) · [Seed diagnostics](diagnostics.csv) · [Run metrics](runs.csv) · [Paired route hashes](routes.csv)

## Two independent data checks

**Toronto.** Contains information licensed under the [Open Government Licence – Toronto](https://open.toronto.ca/open-data-licence/). The [City's multimodal turning counts](https://open.toronto.ca/dataset/traffic-volumes-at-intersections-for-all-modes/) provide a check of the proposed two-peak statistic. The 2020–2029 resource snapshot covers 8 January 2020 to 19 December 2026. Of 384,515 rows and 9,045 count IDs, 3,965 IDs had all twelve distinct same-date quarter-hours at 08:30–10:00 and 16:30–18:00 local time. Sum cars, trucks and buses by approach and left, through or right. Exclude pedestrians and bicycles. U-turns are unavailable. For the 14,144 approach pairs with positive totals at both peaks, median total variation between turn shares was 0.0497 (quartiles 0.0193 and 0.0992). Requiring at least 100 vehicles in each peak gave 0.0403 across 11,040 pairs. These are descriptive, equally weighted approach records with repeated sites. Do not treat them as independent samples, Kathmandu transfer errors or an acceptance criterion.

**Pune.** Matange & Abraham (2026), [Heterogeneous Traffic Count Dataset, Pune (Jan 2023), v1](https://doi.org/10.17632/xnf2k6n288.1), CC BY 4.0. The source is detector output. Our key audit found repeated time and direction combinations within all 115 CSVs in traffic.zip (68,064,443 rows). The data dictionary alone cannot distinguish repeated or cumulative readings from incremental counts. No deduplication, summing, detector-accuracy inference or transfer into KTDT was performed. Confirm semantics and overlapping sessions with the authors before using volumes.

## Reproduction

Run in the configured KTDT Python environment with the original SUMO assets, libsumo, and pandas. Set the external folder to the directory containing traffic.zip and tmc_raw_data_2020_2029.csv. The script verifies the two recorded SHA-256 fingerprints. A refreshed Toronto file requires a separate versioned audit. Raw third-party assets stay outside Git.

```powershell
python scripts/historical_mix.py --workers 6
python scripts/external_counts.py "$HOME/Desktop/KTDT Research Data/External checks"
```

A paper without field access can report this as a robustness study under synthetic demand. Before submission, obtain external methodological review, test the composition effect with fresh seeds and an independent mixed-traffic network, and declare the geometry, transfer and sensor limitations. The present analysis cannot establish field accuracy, police takeover incidence, class-specific miss rates or actual savings.
