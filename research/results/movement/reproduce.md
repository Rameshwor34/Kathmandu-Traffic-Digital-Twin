# Movement controller reproduction

Use the S6 subnet, S8 route cache, Python environment and SUMO 1.29.0
described in [the S8 methods](../../methodology/s8.md). Install the matching
in-process SUMO bindings into the ignored cache. The experiment ran on
Windows with Python 3.12. The bindings printed a PyArrow version warning.
These scripts use XML and CSV for simulation I/O. We checked the new runner
against archived TraCI data before using the results.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
python -m pip install --no-deps --target .ktdt_cache/simlib libsumo==1.29.0 traci==1.29.0 sumolib==1.29.0
python scripts/movement_runs.py
python scripts/check_movement.py
python scripts/movement_dqn.py train
python scripts/movement_dqn.py prior
python scripts/movement_dqn.py unguarded
python scripts/movement_dqn.py learned
python scripts/movement_dqn.py test
python scripts/movement_dqn.py stress
python scripts/movement_dqn.py ablate
python scripts/movement_merge.py
python scripts/compare_movement.py
python scripts/movement_dqn.py bounded
python scripts/movement_dqn.py deadline
python scripts/movement_stress.py
python scripts/movement_stress.py --evaluate
python scripts/movement_stress.py --ablate
python scripts/movement_holdout.py
python scripts/report_movement.py
python scripts/movement_fallback.py
python scripts/movement_fallback.py relief
python scripts/movement_fallback.py longer
python scripts/movement_feeder.py
python scripts/movement_fallback.py reserve
python scripts/movement_fallback.py late
python scripts/movement_fallback.py split
python scripts/report_overload.py
```

The train step saves a candidate under `.ktdt_cache/movement/weights.json`.
Evaluation reads the frozen [weights](weights.json) from this directory.
The runner checks the original route hashes and monitors displayed signals.
It reconciles full and measured teleport counts with SUMO warnings. Nine
actuated and nine fixed-time seed-201 reruns matched every common archived
metric for the same routes. A further check of three seed-201 high-load
max-pressure runs also matched.

## Controller and tuning

A shared Double DQN scores holding the current green or requesting the
highest-scoring competing stage. Every three seconds after minimum green,
vehicles within 150 m are grouped by the next signal and turn. A turn
receives full weight for protected service or when no protection exists.
Yielding service receives 5% weight when protection is available. Closer
and longer-waiting vehicles contribute more. The observation includes
scores, nearby traffic, wait ages, total demand score, green age and
junction identity. This assumes perfect turn detection and a known
scenario demand level. A field implementation would need estimates.

At 2,500 and 3,000 vehicles/h, Keshar Mahal and Durbar Marg use detector
control with stage-specific duration bounds. Durbar Marg's last protected
turn gets a 14-second minimum at 3,000. Below 2,500, all four intersections
use movement decisions. Existing yellow, all-red, minimum green and
movement compatibility rules remain active.

The training data comprise 31,221 transitions on 18 runs using seeds
103 and 104, three patterns and volumes of 1,500, 2,500 and 3,000.
The behaviour policy mixes a pressure rule with 25% random exploration at
unforced decisions. Reward penalizes cumulative local stopped queues
between decisions, with a per-second discount of 0.975. The shared network
has 32 hidden ReLU units. Training used 12,000 batches of 128 and refreshed
the target every 400 updates. Seed 105 informed development. The initial
hybrid's high-load guard and western timing were revised together, so
their individual effects cannot be identified from those validation runs.

In the bounded version a hold vote sets the pressure margin to 12 and a
switch vote sets it to 8, compared with 10 for the rule. The margin scales
with immediate traffic on the current movement. An overdue competing stage
can take precedence at 60 s. The earliest version lacked this priority.
The separate arterial experiment tried actuation on three junctions and
selected a 22 s turn minimum from 6, 14 and 22 on development seeds.
[Its results](arterial.csv) remain separate from the main comparison.

## Interpretation

Delay includes departure delay and time loss for the cohort scheduled in
[600, 2400). Queues and throughput use the S8 definitions. Incomplete trips
sum unfinished and never-inserted vehicles. Delay is a lower bound for these
trips. Full-run teleport starts include warm-up and drain through 3,600 s.
All headline comparisons retain SUMO's 300 s waiting-time rule.

The paired bootstrap uses 10,000 resamples of whole seeds, keeping patterns
and volumes together. Negative differences favour the hybrid. Intervals
describe seed variation only. The design evolved after inspecting S8, so
these comparisons are exploratory. No interval is reported for the four
new seeds. Their results describe synthetic demand only.

## Overload variants

The scheduled controller is available from the make_controller function
in scripts/movement_fallback.py. It accepts a controller context and one of
the five S8 volumes. Each episode starts with fresh controller state.
The report checks paired route hashes and reconciles the warning logs.

The longer variant keeps bounded DQN and raises the last Durbar Marg
minimum to 18 s. The feeder variant uses a 12 s first green at Keshar
Mahal and a 10–20 s first protected turn at Durbar Marg. Other variants
use the deterministic fallback. Relief requests a 20 s protected phase
when a vehicle within 30 m has waited at least 150 s for protected service.
Reserve and late check the Durbar Marg right-turn lane and three upstream
feeder lanes at phase entry. They request 10 s for the turn or 30 s for
the feeder after 90 or 180 s of waiting respectively. Extension counts
record requests. Split changes the two Durbar Marg protected minima from
6 and 14 s to 8 and 12 s. A separate three-case diagnostic with a 45 s
feeder request still produced three measured starts and was dropped
before the full comparison.

### Replay the two measured fallback events

With the original S8 seed 201 routes and the additional seed 304 routes
from the overload experiment in place, run from the repository root.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:SUMO_HOME = (Resolve-Path .venv/Lib/site-packages/sumo).Path
.\.venv\Scripts\python.exe scripts/trace_fallback.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_movement_dqn.py
```

The script runs the full episodes in temporary directories. It checks
the hashes, metrics and full warning records before writing the trace.
For warning timestamp T the rows span T−299 through T, inclusive. Each
sample is taken after the step and before the controller's next decision.
The waiting counter runs from 1 through 300 s. SUMO reports the start
on the following step with warning timestamp T.

`link_24` is the Durbar Marg right-turn indication. It stays blank for
seed 304. The two `short_*_halted` columns give SUMO halting counts on
`1053862210_0` and `1053862210_1` only for seed 304. A blank means the
quantity is outside the scope of that case. The two runs produced the
same CSV on a second execution (SHA-256
`da24e19777b70381dea72bc05efac186123eb3e515f486d739b64dd822d9ac56`).
