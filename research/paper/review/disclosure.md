# How many follow-up jobs were necessary?

**Post hoc audit.** The planned fresh test spent all 213 jobs and abstained. The alternatives below were designed after those outcomes were known. They reveal how the unit of follow-up changes the work required for these particular schedules. They do not replace the [recorded decision](../../results/robustness/prospective/trace.csv).

## Pooled results

Each job repeats one initially incomplete controller–schedule run from time zero. The counts exclude common first-hour runs. The table reports jobs and simulated seconds from restart. The one-second step makes those seconds equal to the number of simulation steps.

| Five options, 300 s waiting timeout | Whole arms | Individual jobs | With early abstention | Full follow-up |
|---|---:|---:|---:|---:|
| Original draws, pressure at 30 s | 123 / 660,580 | 55 / 303,500 | 55 / 303,500 | 843 / 4,815,780 |
| Same draws, pressure at 20 s | 130 / 699,190 | 54 / 296,730 | 54 / 296,730 | 850 / 4,854,390 |
| Fresh draws, pressure at 30 s | 213 / 1,237,530 | 213 / 1,237,530 | 5 / 36,000 | 213 / 1,237,530 |

The original panels certified actuation. The fresh panel never certified a controller. No comparison measures wall time or accounts for changes in parallel scheduling. See [all replays](disclosure.csv) for the two constituent blocks of each panel.

## Rules using only the outcomes revealed so far

The five controllers are fixed time (F), coordination (C), actuation (A), pressure (P) and nominal Webster (W), in tie order. The certificate in Section 5.12 requires a strictly negative largest adverse gap under unrestricted nonnegative additions to open trips. We add reported integer milliseconds across both replicates in each draw. A draw remains open for an arm whenever either replicate still has an open trip.

1. **Batch.** Choose the arm with smallest current maximum case-mean regret among arms with unrequested jobs. Reveal all of its jobs and recompute the certificate. This reproduces the whole-arm ordering.
2. **Fraction.** Keep the arm ordering, but within each arm reveal one job at a time, largest first-hour open fraction first, smaller seed on ties. Check the certificate after each job. Finish that arm before changing arms unless the test stops.
3. **Screen.** If a job still has an open trip at 7,200 s, its arm cannot be certified under this rule. Defer its remaining jobs while any arm without this finding still has unrequested jobs. If every arm has such a finding, stop with no choice. Otherwise revisit deferred arms as needed. Even an arm that cannot win can affect the reference used to compare the others.

The screen can cost more. In the second original 30 s block, it used 32 jobs against 29 for the fraction rule. After a pressure job remained open, the screen tried Webster, fixed timing and coordination before returning to pressure. On the pooled fresh panel, actuation seed 180086 still had 20 open trips. At seed 180085, pressure, Webster, fixed time and coordination still had 150, 253, 493 and 592 respectively. These five outcomes suffice to prove no further job in this design could certify any controller. They cannot identify the eventual recorded leader or the size of its lead.

## A hindsight minimum for the two original pooled panels

The bound concerns the fewest **jobs for a positive certificate**, with individual disclosure allowed and the 7,200 s limit fixed. There are two steps.

* Each rerun increases or preserves recorded cost. A final record is either complete or still subject to an unrestricted nonnegative addition. Thus every completion of the full audit is also a completion of any partially revealed panel. A certificate at an earlier stage must agree with the full audit. A controller with an open cell cannot be certified since that cell alone can receive arbitrarily high additional delay.
* In both original panels only actuation is certified by the full audit. All 53 initially open actuation jobs are therefore necessary. Revealing them alone leaves actuation behind pressure on recorded regret, at 40.2551 versus 38.6188 s for the 30 s interval and 43.2121 versus 39.2852 s for 20 s. At least one more job is necessary. Adding pressure seed 1118 for 30 s gives a worst gap of −0.7203 s. Adding pressure seed 1117 for 20 s gives −2.0921 s. Each exhibits a sufficient set of size **54**, matching the lower bound.

The witnesses used final outcomes to search for a sufficient set. No job order was fixed in advance for this search. The result does not establish an optimal online policy or minimum number of steps. In the 30 s replay the fraction rule requested pressure seed 1117 before 1118, producing a 55-job certificate at −6.0885 s.

## Reading and reproducing the audit

Run `python scripts/review_disclosure.py` from the repository or author archive with NumPy. Run `python -m pytest -q tests/test_robustness/test_disclosure.py` to check the masked decisions, batch accounting and examples. The inputs are the original R2 high-tier runs, matched clearance and challenge runs and fresh-schedule records. No SUMO installation is required.

In [disclosure.csv](disclosure.csv), block 0 pools the two blocks. Rows labelled required and witness are hindsight calculations. The witness search looks only one job beyond the required set. An absent witness gives no minimum beyond this search. A_s and P_s give the current recorded regrets in seconds per scheduled vehicle. The candidate is the current minimiser. Only a controller letter in result indicates a positive certificate. Open means more evidence is needed, impossible means every arm has a trip still open at the design limit, and exhausted means no further job remains. The last arm and seed identify the last listed job, which has no special decision meaning within a whole-arm batch. No inference about calibrated traffic follows from these conditional simulations.
