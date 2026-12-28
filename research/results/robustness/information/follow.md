# What happens when an officer hands the signal back?

At the simulated Narayanhiti Path / Hattisar Sadak junction, a takeover left a larger delay penalty under actuation than under fixed timing. The size of that penalty depends on the traffic sample and SUMO's treatment of stuck vehicles. A separate test found no clear difference in mean delay between random and motorcycle-only detection loss.

[312 replays](follow.csv) · [Paired estimates](follow_summary.csv) · [Field instructions](fieldwork.md) · [Original screen](README.md)

## What changed after the first screen?

The pilot used a single ten-minute intervention and six traffic seeds. This follow-up holds out that pilot draw and uses the next four medium-uncertainty draws at a nominal 2,500 vehicles/hour. Three patterns times four draws times two replicates give 24 route files. They are new to these interventions, already used in R2. We use 120 baseline replays, 120 overrides and 72 masked max-pressure runs.

Each controller receives the same routes, seed and intervention times for a given case. Before the override, the corridor queue and the measured signal trace must equal the untreated replay. Each reference delay must reproduce R2 within 0.001 seconds. The simulated officer cycles through stages with 25-second greens at junction 31151322. The controller retains its clearance rules. SUMO actuation keeps the remaining phase time at the handoffs. The scripted controllers resume their normal decisions on the current stage.

We sampled starts uniformly from seconds 720–1080 and lengths from 300–720 using a generator seeded with 8319000 plus the route seed. The realized starts ranged from 727 to 1067 and durations from 320 to 701 seconds. These distributions are assumptions. They do not estimate how officers direct traffic.

## Paired results

Delay is the change from each controller's own baseline in seconds per vehicle. A small penalty does not imply that the baseline itself was good. Intervals are descriptive 95% percentiles from 5,000 paired bootstrap resamples of four draws within each traffic pattern, keeping replicates together. Four draws per pattern give limited precision.

| Controller | Mean delay change [interval] | Recovered by 7 min, 60 s window | Recovered by 7 min, 180 s window | Mean extra stopped vehicle-seconds in first 10 min |
|---|---:|---:|---:|---:|
| Fixed | +0.2 [−10.4, 11.2] | 24/24 | 24/24 | −38 |
| Coordinated | +15.2 [−4.4, 34.3] | 21/24 | 19/24 | +3,681 |
| Nominal Webster | +53.3 [30.9, 76.4] | 12/24 | 12/24 | +13,769 |
| Actuated | +84.1 [51.2, 119.9] | 13/24 | 10/24 | +18,757 |
| Max-pressure | +75.9 [49.7, 105.7] | 13/24 | 10/24 | +17,209 |

For each candidate window beginning after handback, compare the mean number halted across the controller's approach edges with the same seconds of the untreated run. Recovery is the first window whose mean is within the larger of two vehicles and 5% above baseline, or below baseline. A three-minute window averages over a longer period and does not require every second to pass. Neither rule guarantees lasting recovery. The 420-second cutoff leaves room for either window in every replay. Capped means assign 420 seconds to every later or unobserved recovery. The raw records retain censoring through second 2400. The excess queue metric sums the paired difference over the same 600 seconds after every handback.

**Decision.** Recovery varies in simulation. The field frequency condition is unresolved. Collect one uninterrupted hour at each of two junctions before fitting any takeover model. Two hours alone cannot establish a stable citywide frequency.

## Does motorcycle bias starve one phase?

Under max-pressure, both masks hide the same rounded 10% of scheduled vehicles and the same rounded 10% of the scoring cohort. Motorcycle-only loss draws exclusively from motorcycles without replacement. Correction multiplies each detected motorcycle's contribution by the inverse of its known inclusion probability separately inside and outside the scoring cohort. It assumes the mask probabilities are known.

Relative to random loss, motorcycle-only loss changed mean delay by −1.25 seconds per vehicle [−19.84, +19.46]. It reduced delay in 13 of 24 pairs. Correction versus uncorrected motorcycle loss changed delay by −7.71 [−27.19, +12.75]. These intervals allow both benefits and harms. An equivalence margin was never set, so a null result cannot establish equal effects.

At the target signal, A is the full green state `GGgGrrrrrr` serving the southern approach, and B is `rrrGGgGGgg` serving the east–west movements. The east-side left turn can continue during both stages. We exclude clearance states and count the longest continuous absence of each full state, including clipped ends of the 1,800-second window. This is a service opportunity measure. It cannot identify a waiting driver without a movement-level queue trace.

Motorcycle-only loss lengthened the longest A gap by 16.67 seconds on average [−6.67, +38.13] versus random loss. Its maximum was 226 seconds, compared with 196 under random loss. Neither main green disappeared for a whole scoring window. With correction the maximum A gap reached 286 seconds. **Pause the class-effect claim** until independent street labels give actual class-specific errors.

## Limitations and reproduction

Across all 312 simulations there were 1,198 teleports, 22,902 unfinished and 20,700 never-inserted vehicle records. There were zero collision counts, signal violations or short all-red events. Excluding pairs with teleports leaves only six correction comparisons and flips the mean correction effect to +16.65 seconds. Such filtering selects different demand cases. Retain the unfiltered estimate and report the sensitivity.

From the repository root, use the same SUMO 1.29.0 environment and medium-tier R2 route cache as the [original screen](README.md). The last two commands require only the checked-in results and Python dependencies.

~~~powershell
python scripts/probe_information.py --follow --workers 6
python scripts/analyse_follow.py
python scripts/analyse_follow.py --check
python -m pytest tests/test_robustness/test_follow.py
~~~

The [subsequent audit](decision_audit.md) measures individual red waits in these same max-pressure runs. It explains why the original gate could never act and why the corrected rule stopped after a separate 162-pair check. These follow-ups do not reopen the general crossover claim.
