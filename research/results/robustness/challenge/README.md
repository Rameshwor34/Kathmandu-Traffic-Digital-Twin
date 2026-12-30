# Adversarial review of the signal decision

**Hold for scientific and author review.** The result supported here is a way to decide whether unfinished trips could change the winner in a fixed simulation. The evidence does not establish the best controller for Kathmandu. The most serious counterexample is the combination of a shorter pressure interval and no waiting-time teleports.

The [challenge design](plan.md) was frozen at 78868ee after earlier results were known. The [allocation exercise](stopping.md) was recorded at cfc793b after inspecting the original outcomes. Both are post hoc. The study adds 2,304 one-hour Kathmandu simulations with matched extensions, reusing the 576 schedules in the existing high-uncertainty panel. No tuning or new external traffic was added. Two blocks reuse the same nominal conditions. They are too few to estimate generalisation across cities.

## Decisions and their limits

| Waiting timeout | Pressure interval | Two-arm leader at one hour | Two-arm leader after extension | After extension with unrestricted residual costs |
|---|---|---|---|---|
| 300 s | 30 s | Actuation | Actuation | Actuation by at least 38.29 s, rounded |
| 300 s | 20 s | Actuation | Actuation | Actuation by at least 34.51 s, rounded |
| Off | 30 s | Actuation | Actuation | Unresolved |
| Off | 20 s | Actuation | Pressure | Unresolved |

The endpoint is the largest case mean of within-draw regret, in seconds per scheduled vehicle. With the timeout enabled the two five-family panels also retained the same minimiser. Turning the timeout off was tested only on paired arms. Pressure at 20 s led both blocks on recorded extended regret with timeout off. It had only a 0.63 s pooled mean delay advantage, below the descriptive 2 s margin. The two objectives answer different questions.

Removing balanced draw 27 at 2,500 veh/h (seeds 783 and 784) reverses that regret choice. The replicate-only decisions disagree. Removing five individual draws reverses the mean-delay choice in five separate leave-one-out comparisons. Retain all records. The original five-family extended actuation choice survives single-case and single-draw deletions on regret, a cross-fitted reference, cohort weighting of mean delay, and a worst absolute case-mean objective. The win-frequency choice is less stable in this panel. Mean delay and minimax regret agree in the main pooled comparisons, so the example does not establish that the latter improves on mean delay.

[Quality counts](quality.csv) cover new runs only. All 1,728 timeout-off runs had zero teleport starts. The three newly flagged pressure runs missed four stage states during the first hour. A stage visit is distinct from detector coverage. Keep these diagnostic records. The absence of reported collision or signal timing errors is not a safety finding. Gridlock, selection of the development grid and real-world detection errors remain outside the residual-cost model.

## Why the proof matters

Equation (1) uses one attainable assignment for both competitors in a rectangular cost set. A pair of independently maximised regret scores need not describe the same assignment. Equation (2) gives an exact uncapped comparison using the cheapest complete option separately in each draw. Any open candidate cell precludes an uncapped guarantee. Otherwise the proof clips all its open competitors above the lowest fixed cost. This is deterministic partial identification of a decision on the sample. The best and worst admissible assignments need not describe physically reachable completions. The tests exercise small adversarial panels and reproduce the earlier clipped box from a separate integer calculation.

Masking the remaining outcomes after exposing the 53 actuation and 70 pressure extensions gave a guaranteed 29.15 s lead, compared with 38.29 s using all 843 extensions. Only the latter is the full-data figure. The second-pass step counts of 660,580 and 4,815,780 include restart from zero. The study actually ran every extension. The fewest-jobs rule tied the regret ordering in both pooled five-arm panels. Neither superiority of an ordering nor prospective runtime savings follow. The new application is the common-panel comparison and the use of incomplete records to guide follow-up. We make no first-publication claim. Related work includes [Manski on missing outcomes](https://doi.org/10.1016/j.jeconom.2006.06.006), [Greco and colleagues on necessary preference](https://doi.org/10.1016/j.ejor.2007.08.013), [Boutilier and colleagues on regret-guided elicitation](https://ijcai.org/proceedings/2005/19) and [Nguyen and colleagues on traffic censoring](https://arxiv.org/abs/2611.27435).

## External validity

The [Cologne audit](col_diagnostics.csv) matched first-hour warning IDs and lanes to each vehicle's route and the signal controlling its next movement. Of 1,238 starts across the two pressure implementations, 1,044 map to signal 247379907 or the cluster beginning 1098574052. Nine lack an assigned signal. None of the 1,229 located starts maps to the junction with the omitted stage. Location alone cannot rule out upstream interactions. Each arm used 111,665 scheduled cohort records across runs, including 3,445 with no controlled turn. Counts of distinct paths sum within-run counts. Removing one development seed changed actuation's setting once in six checks. The selection held when omitting individual evaluation levels or draws. The network differs, but the team, software and many implementation assumptions are shared.

## Reproduce

Run from the author archive or repository with Python 3.11+ and NumPy. The second command also requires pytest.

~~~powershell
python scripts/analyse_challenge.py
python -m pytest -q tests/test_robustness/test_challenge.py
~~~

[Runs](runs.csv) lists each new job. Timeout −1 disables waiting-time teleportation. A denotes actuation, P20 and P30 pressure intervals, F fixed time, C coordination, W nominal Webster and V adaptive pressure. Horizon 7200 denotes follow-up through clearance or the cutoff. Already complete cohorts retain their first-hour scores. Block 0 pools both blocks. The separate blocks are 1 and 2. [Scores](scores.csv) and [choices](choices.csv) give all decisions. Positive adverse gaps admit reversals, zero admits a tie and inf denotes unbounded adverse loss. [Allocation](allocation.csv) masks unrevealed outcomes. [Influence](influence.csv) reweights the remaining draws equally inside each case. [References](references.csv) compares cross-fitted route-replicate regret, vehicle-weighted overall mean, worst case delay and regret against the best policy for each case mean. [Development](development.csv) is the external leave-one-seed-out audit. Removing one seed also changes nominal-level weights.

Full reconstruction requires the original [clearance inputs and caches](../clearance/), installed KTDT, SUMO 1.29.0 and the pinned RESCO source. Run the following in a reproduction checkout. The final check compares against the recorded manifest. Use the analysis option --write only to intentionally regenerate the tables and manifest.

~~~powershell
python scripts/run_challenge.py --workers 6
python scripts/audit_challenge.py --resco $resco
python scripts/analyse_challenge.py
~~~
