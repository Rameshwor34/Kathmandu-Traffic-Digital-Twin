# Prospective check of the 3,000 vehicles/h fallback

## Question and fixed inputs

Does the deterministic fallback reduce measured teleport starts compared
with bounded DQN on fresh synthetic traffic? This is a new-seed replication
using the same model and software. It cannot establish real-world accuracy.

Freeze the controllers, weights, network and S8 demand generator at
`5ed736352235c8d67b982b72a28af71e604678d2`. Use SUMO and libsumo 1.29.0.
The parent network SHA-256 is `053f1dd9a41e7e39dcc6026274ef0f31956e4e26d79e54c445522764215fa914`,
the subnet is `4a08722f950a2f71a0f6aedc3f8de4260957cc717b03e6acf0607917973176bd`,
and the weights are `a95a0ae44f679507b86ecfd551768019d4e8c0670c029e2226b0b61b70df5dab`.

- Use seeds 401 through 412 inclusive for both demand and simulation.
  These are outside the training, development and reported comparison sets.
- Cross each seed with balanced, north_south and to_centre at 3,000 vehicles/h.
  Use identical route bytes within each pair. Run the existing bounded
  and fallback modes with bias 14, with fresh controller state each time.
  This gives 36 pairs and 72 episodes. No interim selection or retuning.
- Use one-second steps, 600 s warm-up, 1,800 s measurement and 1,200 s
  drain. Keep the 300 s teleport threshold and existing signal checks.
  Require complete pairs, matching route hashes and reconciled warnings.
  If an execution fails, correct the execution problem and rerun the same
  cases. Never substitute seeds or drop a failed case.

## Analysis agreed before execution

The primary outcome is the number of teleport starts in the warning-time
interval [600, 2400) per episode. Compute fallback minus bounded within
each pair and average over patterns within seed. Average these 12 values.
Use the existing S8 comparison convention of 10,000 bootstrap resamples
of whole seeds (NumPy default_rng, seed 1821), taking the 2.5th and 97.5th
percentiles. Call the reduction supported only if the unrounded upper
endpoint is below zero. An interval containing zero is inconclusive.
Show the event totals and number of affected runs because events cluster.

Report secondary outcomes descriptively, including full-run starts,
unfinished plus never-inserted cohort vehicles, measured collisions, mean
delay, and the same paired interval for delay. Include all three demand
patterns separately. Give each case equal weight. Unfinished-trip delays
are lower bounds. Do not pool earlier cases or change the demo default.
