# Should a signal plan assume more traffic than the count says?

Frozen on 1 January 2027 before any schedule of this study was generated. Two things were known. On 216 older schedules, planning for 30% too little traffic cost 14.92 s more than planning for 30% too much, and 30% too much was 2.72 s better than the truth ([signed errors](../information/signed.md)). Those schedules are not reused here. The count errors below were first computed on all days, then restricted to weekdays before this plan was written, because a weekday count compared with a Sunday measures the calendar and not the count.

## Why this is open

A 2002 source reported by [Yin 2008](https://doi.org/10.1016/j.trb.2008.03.005) advised timing plans for 90th-percentile volumes. A Florida simulation thesis reported the opposite, that plans from average flows performed best ([FAU](https://fau.digital.flvc.org/islandora/object/fau%3A31599)). Neither was read in full for this plan. [Heydecker 1987](https://doi.org/10.1016/0191-2615%2887%2990023-3) showed that variable flows make average-flow plans costly. Quantile forecasts for signals also exist ([IEEE 8264514](https://ieeexplore.ieee.org/document/8264514)). Padding a volume is therefore not new. What is tested here is whether the amount of padding can be taken from a simulated delay curve and a measured count error, and whether it then helps on new schedules.

**An exact fact about Webster plans.** Flow enters only as the ratio of flow to saturation flow. Multiplying every counted flow by k gives the same plan as dividing the assumed saturation flow by k. A test checks this. So a planning factor and a saturation-flow setting cannot be told apart, and a shared count error is a movement along one curve. Once the flow ratios sum to 0.95 the cycle stays at its 90 s ceiling and only the green shares matter. Too much assumed traffic can lengthen the cycle only up to that ceiling. Too little shortens it, and a short cycle loses more of each hour to yellow and all-red.

## Design

* Same map, routes, demand generator, medium uncertainty tier, nine cases (three patterns, 1,500, 2,000 and 2,500 veh/h), SUMO 1.29.0, one-second step, 300 s waiting timeout, [600, 2400) s cohort counted to 3,600 s, and R1 settings (saturation flow 1,200, 90 s ceiling). Delay is departure delay plus time loss, including unfinished and never-entered vehicles.
* **Development.** 9 cases x 8 new draws x 2 schedules, each with 14 Webster plans built from k times the true expected flow, k from 0.4 to 3.2. 2,016 runs.
* **Count error.** UTD19 weekday hours, 07:00 to 20:00, detectors with at least 100 veh/h/lane. The counted value is the same hour on one earlier weekday. Spread of the log ratio is split into the part shared by a city in that hour and the part of each detector. The model is lognormal with median one and the median city spread of each part, 0.053 shared and 0.135 per detector ([all cities](count_errors.csv)). These are foreign detectors. They are not Kathmandu counts.
* **Choice.** Average the development curve over the shared error and take the factor from 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 2.0 with the lowest case-balanced mean. Ties go to the smaller factor. The detector part is left out of the choice and included in the confirmation.
* **Confirmation.** 9 cases x 16 new draws x 2 schedules. Six arms: count with factor 1, count with the chosen factor, count with every cycle at the ceiling, truth with factor 1, truth with the chosen factor, and actuated control with perfect detectors. 1,728 runs. Each draw gets one count, shared by its two schedules. If the chosen factor is 1.0, the padded arms are dropped and the ceiling arm takes the primary test.

## Test

Primary: counted with the chosen factor minus counted with factor 1. Average the two schedules, giving 144 draws. Report the case-balanced mean with a 95% interval from 10,000 bootstrap resamples of draws within case, and a two-sided sign-flip test over draws at 0.05. Call it useful only if the interval excludes zero and the gain is at least 2 s.

Secondary, without a significance claim: the same difference when the count is true, ceiling minus chosen factor, chosen factor minus actuated, each case, each block, and the range when every open trip gains between 0 and 300 s against the finding. Publish every outcome. Do not add draws, change the grid or retune after seeing confirmation results.

A few jobs may be run first to measure speed. They are part of the same fixed design and write no table.

## Limits set in advance

Synthetic demand, one uncalibrated corridor, one fixed-time method, and lognormal errors that understate the long tails of real counts. A positive result is a rule for this model. The equality above means it also depends on the assumed saturation flow.
