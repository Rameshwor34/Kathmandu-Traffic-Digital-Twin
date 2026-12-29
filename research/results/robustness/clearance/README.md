# What changes when we follow the unfinished trips?

**The same selection procedure chose actuation on both networks. Only the Kathmandu experiments showed a persistent disagreement with win frequency.** The distinction matters for the [manuscript](../../../paper/draft.pdf). Choosing by regret was useful on these congested Kathmandu simulations. It gave no improvement over win frequency in the Cologne holdouts. Neither result supports a field recommendation.

| Evaluation | Most wins | Minimum mean delay | Minimum maximum case-mean regret | Held-out reduction in regret, s/vehicle |
|---|---|---|---|---|
| Kathmandu, one hour | Pressure, 146/288 | Actuation, 107.47 s | Actuation, 13.23 s | 30.48 and 20.00 |
| Kathmandu, extended | Pressure, 147/288 | Actuation, 119.62 s | Actuation, 23.69 s | 20.62 and 24.74 |
| Cologne, five families | Actuation, 47/48 | Actuation, 60.25 s | Actuation, 0.26 s | 0 and 0 |
| Cologne, six families | Actuation, 46/48 | Actuation, 60.25 s | Actuation, 0.95 s | 0 and 0 |

The first three columns pool independent draw blocks within network. The last column selects on block one and scores on block two, then reverses roles. The two Cologne rows hold at both horizons. All three rules there chose actuation on both blocks. Under the five-family primary test, actuation won 23 of 24 and 24 of 24 draws. The largest case-mean regrets were 0.526 and 0.000 s. Adding adaptive pressure changed the oracle benchmark. A held-out difference of zero reflects the same selection and gives no evidence of equivalence between controllers.

## Kathmandu at high uncertainty and zero imposed misses

All 843 replayed runs matched their original records. Of 191,400 initially open vehicle–run records, 182,165 finished during follow-up. At two hours 4,434 remained unfinished inside the network and 4,801 had yet to enter. The 92 affected runs included 43 coordinated, 40 fixed, eight nominal Webster and one pressure run. No actuation cohort remained open. These totals count the same scheduled vehicle separately under each controller.

| Further cost limit | Individual records above limit | Affected draw means above envelope | Worst pooled gap at one hour | Worst pooled gap after extension |
|---|---:|---:|---:|---:|
| 300 s | 156,915 | 313 | −20.11 s | −38.29 s |
| 1,200 s | 78,671 | 67 | +18.85 s | −38.29 s |
| 3,600 s | 0 | 0 | +109.36 s | −38.29 s |

The first two counts compare accrued increments with the original allowance on 191,400 records and 454 affected cells. A small cap can preserve the decision mathematically while excluding many realised increments. A larger box can permit a reversal that never occurs. The two gap columns reset the cap at each respective horizon. A positive gap allows a rival to beat the original choice. At one hour the first possible tie was at approximately 750.11 s per outstanding trip and the first possible 2 s disadvantage at 792.73 s. These are sensitivity thresholds on rounded scores. The original envelopes are not a clearance forecast.

### Why the remaining trips cannot reverse this choice

This [additional analysis](uncapped.csv) is post hoc. In the extended panel, actuation has no open trips. Whatever nonnegative additions accrue elsewhere, the minimum delay on a draw cannot decrease, so the regret of actuation cannot rise. A rival's regret on that draw must be at least the positive part of its current delay minus the fixed actuation delay. Average this lower bound over draws and take the largest case mean for each rival.

The pooled ceiling on actuation regret is 23.69 s. The corresponding floors are 61.98 for pressure, 132.24 for Webster, 690.18 for fixed and 789.32 for coordinated. Pressure attains its floor on the unadjusted extended records. The smallest possible lead is therefore 38.29 s per scheduled vehicle, rounded to two decimals. The separate block leads are 24.74 and 20.62 s. These are properties of these recorded costs under nonnegative additions. They do not cover a change to the timeout, demand after the hour, controller settings or network.

For a sharp pairwise comparison without a finite cap, replace every open cell's upper endpoint by the larger of its current cost and the completed arm's cost in that draw. Any feasible assignment can be clipped to these endpoints. The draw minimum is unchanged, the completed arm's regret is unchanged and rival regret cannot rise. Conversely, each clipped assignment was already allowed. Thus equation (1) on the clipped box gives exactly the same worst pairwise gap. The script omits panels where the chosen arm itself has unfinished trips. A small exhaustive example and a separate integer implementation of the decision scores are in the [tests](../../../../tests/test_robustness/test_clearance.py).

## Quality limitations

* The 843 Kathmandu replays recorded 16,225 first-hour teleport starts and 25,191 starts cumulatively under extension. These logs cover the affected subset only. Runs that had already completed their cohorts contribute their existing scores to the decision comparison.
* Cologne had 1,246 first-hour teleport starts across evaluation runs, of which 1,243 followed waits while yielding. The counts were 608 for pressure, 630 for adaptive pressure and eight for actuation. The other three families had none. In the first hour, 36 emergency-braking warnings were recorded. All 141 outstanding evaluation records across 13 runs cleared during extension, including 14 that accumulated more than 300 s of additional cost.
* The replays and external evaluation recorded zero collision involvements, signal timing exceptions, short clearance flags, unsafe-green or detector warnings. An absence of warnings cannot establish road safety. Heavy intervention in the pressure runs, stage skipping and conditional coverage all matter more for interpretation than the ranking alone.

## Replication design and scope

The [frozen design](plan.md) was committed at [cf6f1f7](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/commit/cf6f1f7061db263f62c18f858833f6e882cabe56) before scoring new runs. Kathmandu reuses previously analysed routes. The Cologne draws, tuning and congestion perturbations are new. Site, routes, network and demand construction differ. Both use SUMO 1.29.0, the KTDT controller code and the same research team. Independent routes and a different network do not supply independent investigators or measured travel times.

### External network

[Signal initialisation](preflight.csv) used no demand. Cologne3 also passed the screen. We chose the larger passing network, Cologne8. Both Ingolstadt networks raised unsafe-green warnings. The source is [RESCO at f1ed9a1](https://github.com/Pi-Star-Lab/RESCO/tree/f1ed9a174f8de41fc9d8689373b836bc882570dc/resco_benchmark/environments/cologne8). The [template record](template.json) identifies the network, demand, routed paths, offsets and downstream assumptions.

* All 2,046 passenger trips retain their departure schedules shifted by 25,200 s. Duarouter supplies one path per ID. The 1,256 eastbound, 699 westbound and 91 zero-displacement trips have directional weights of 1 + tilt, 1 − tilt and 1. We normalise before independent stochastic rounding, so each target volume holds in expectation. Unchanged unit weights reproduce the same schedule. The two development seeds at unit demand therefore vary simulator randomness only.
* All arms receive the same frozen routes and SUMO seed within each replicate. Common seeds need not couple every car-following random draw after trajectories diverge. Nominal demand defines expected Webster movements. The most frequent next signal and approach for a departure edge approximate downstream pressure, with ties resolved by first occurrence. This approximation can miss competing routes. Coordination advances the first stage according to projected eastward displacement. Neither is a site-optimised timing design.
* The [candidate grid](plan.md) uses zero-based indices in [tuning.csv](tuning.csv). All six families receive 18 development runs each. The equal-case choice takes the first exact minimum. Both plans selected 110 s, actuation 180 s and a 5 s gap, pressure 30 s, Webster 1,200 veh/h/lane with a 90 s cap, and adaptive pressure 20 or 30 s. Pressure first decides at six seconds of green, resets on stage change and retains the current stage on ties. The adaptive rule sets its next interval using the count at this decision. It is a comparator for this study, with no claim of optimality.
* Evaluation uses two independent eight-draw Latin hypercubes per case, using Python Random seeds 96101–96106 in level then block order. Columns use randomised strata and independent shuffles. There are 48 draws and 96 schedules, each scored on six arms. Volume and tilt are assumptions. The two blocks do not support a population confidence interval, an equivalence test or a pooled two-city effect.

### Service and simulator interventions

[SUMO's jam threshold](https://github.com/eclipse-sumo/sumo/blob/main/docs/web/docs/Simulation/Traffic_Lights.md#detectors) lets the actuator consider loops that would otherwise be ineligible and disregard jammed detections. We used 30 s only on the external network. Consequently this is a transfer of the five-family selection procedure with new tuning and geometry-specific settings. We verified at least one incoming detector lane for each actuated service stage, 33 distinct loop lanes, and all 25 stage states displayed. Neither detector representativeness nor actual field performance follows. The timing monitor checks observed transitions, with unknown initial dwell. An overlapping movement may stay green through a clearance. Collision counts refer to SUMO's active checks only.

An unvisited stage triggered a post hoc audit with identical seeds, settings and routes. [All 228 replays](stage_audit.csv) matched every one-hour metric, including 36 development and 192 evaluation pressure runs. They are excluded from sample counts. Each omitted the third service stage at signal 256201389. Across schedules there were zero to two scheduled traversals of its movements. Every scheduled edge pair also had green in a displayed state. This checks availability at the movement level. It does not measure timely service, lane-specific access or absence of starvation.

[SUMO teleports](https://sumo.dlr.de/userdoc/Simulation/Why_Vehicles_are_teleporting.html) intervene in movement and can affect delay. Their 300 s timeout does not cap total or residual delay. We retain every evaluation run. We inspected warning logs after seeing stage omissions and unequal teleport counts. Event counts include repeated starts and noncohort traffic. Cohort-linked counts use IDs, even for starts outside the scoring window. The intervention audit and numerical tipping caps are post hoc diagnostics. No controller was changed.

### Reading the records

* [Development](development.csv) is restricted to the first hour. [Cologne evaluation](cologne.csv) covers all arms. [Kathmandu replays](kathmandu.csv) cover only the 843 affected rows of the [original high tier](../r2/runs_high.csv). Keep the 2,037 complete rows unchanged and omit informed Webster throughout this comparison. Every extension restarts from zero with the same route file and seed. We check the original mean to 0.001 s, counts, route digest and diagnostics. Previously completed trips must keep their arrival and accrued cost within XML precision. Runs have no new scheduled arrivals after 3,600 s. Uninserted traffic can still enter. We check for an empty simulation every ten seconds after the first hour.
* Costs are time loss plus departure delay. A scheduled vehicle absent from tripinfo is charged elapsed time since scheduled departure. The cohort contains departures scheduled in [600, 2400) seconds. Trip tables give the increase in cost for each initially incomplete vehicle in [Kathmandu](kathmandu_trips.csv) and [Cologne](cologne_trips.csv). The same scheduled vehicle can appear under several policies. These are vehicle–run records. Trips still pending at the limit supply only accrued increments.
* In [quality.csv](quality.csv), [events.csv](events.csv) and [interventions.csv](interventions.csv), 7200 labels the extended scoring rule. Actual stop times can be earlier. For a complete one-hour cohort, we copy the first-hour outcome and diagnostics. For an extension, end counts cover the simulation from time zero. Never add the two cumulative counts. The fields teleports and collisions cover steps 601 through 2400. Fields with the all prefix cover all simulated steps. The Kathmandu log audit describes only replays. Missing detector warnings, collision involvement and timing exceptions would require a diagnostic interpretation.
* [Decision records](decisions.csv) use block 0 for pooled results, 1 and 2 for separate blocks. Average replicate means before comparing arms. Split ties, weight nominal cases equally, and take the largest case average of draw-level excess over the best arm in the same choice set. [Held-out reductions](held.csv) subtract the regret of the training block's minimax choice from that of the training block's win choice on the other block. The 2 s margin is descriptive.
* [Residuals](residuals.csv) distinguish individual increments from cells indexed by case, draw and arm. A cell exceeds the envelope if its two-replicate mean increment exceeds the cap times the mean unfinished fraction by more than 0.001 s. Borderline cases account for rounding of the two recorded means. An open cell may retain unobserved excess. [Bounds](bounds.csv) use the original shared-panel construction of equation (1) at each horizon. [Thresholds](thresholds.csv) use 32 bisections on the nested boxes from 0 to 3,600 s. The first threshold permits a tie or worse, the second a 2 s disadvantage. A value above 3,600 means no crossing in this range. [Figure data](curve.csv) use 30 s increments. These are conditional stress tests, without a fitted probability or physical queue model.

## Reproduce

Use Python 3.11+ with NumPy in the author archive or checkout. Matplotlib and pytest are required for the second and third commands respectively.

~~~powershell
python scripts/analyse_clearance.py
python scripts/plot_clearance.py
python -m pytest -q tests/test_robustness/test_clearance.py
~~~

The default analysis checks file digests, complete cell pairing, seed ranges, stratification, setting selection, replay identities, trip accounting, stage and intervention counts, and the derived tables. A second test recomputes wins, mean delay and regret from integer millisecond totals. The [claim ledger](claims.csv) links the paper to these records.

For full simulation use a separate checkout with KTDT installed, the original [R1](../r1/) and [R2](../r2/) network inputs, SUMO 1.29.0, matched libsumo and duarouter on PATH. Set SUMO_HOME and point $resco to a clean checkout of the pinned RESCO commit. Preserve the source line endings used for input digests. The shared controller code is pinned by the R1 harness hash. The first two commands rebuild nominal design shares and route caches if missing.

~~~powershell
python -c "from traffic_twin.robustness import batch as b; b.prepare(b.load_study('r1'), [], 1)"
python scripts/run_r2.py prepare --tier high --workers 4
python scripts/screen_cologne.py --resco $resco
python scripts/run_clearance.py --workers 6
python scripts/run_cologne.py --resco $resco --workers 4
python scripts/audit_cologne.py --resco $resco --workers 4
python scripts/clearance_logs.py
python scripts/analyse_clearance.py
~~~

Fresh runs can take considerable time. XML snapshots and logs remain in .ktdt_cache/robustness/clearance. Start with an empty clearance cache for an independent replay. The analysis option --write regenerates the manifests and tables for a new analysis revision. Do not use it to check a reproduction against the published digests. Raw third-party files and private observations are excluded.
