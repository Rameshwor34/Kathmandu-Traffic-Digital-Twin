# Four-signal learning pilot

Run `python -m ktdt.build_all --only ml_layer` after S8 tuning and evaluation.
The script checks the subnet and route hashes, then trains one shared DQN
sequentially on 12 synthetic SUMO episodes (seeds 101 and 102). It freezes
the weights and disables exploration for 12 episodes on seeds 201 and 202.
Both splits cross three S8 demand patterns with 1,500 and 2,500 vehicles/h.
The agent holds or advances the stage, subject to the existing clearance
driver. Its reward penalizes accumulated approach queues. The online and
target networks use one hidden layer of 32 units. The run made 20,768 updates.

The unweighted mean of the 12 test episode mean delays was **665.98 s**
for DQN and **62.82 s** for S8 actuated on identical routes. DQN lost on
all 12 pairs and had 161 teleport events and zero collisions. Training rows
use the gap_3 reference. Keep the learned policy experimental. Investigate
phase occupancy, action frequencies and reward scaling before tuning it
on additional training seeds.

A separate graph convolution predicts each signal's queue 30 seconds ahead
on these DQN traces. Each node combines its own current, 30 s and 60 s lag
values with the mean of its incoming neighbours at each lag. A shared ReLU
layer learns weights for both sets of features. Windows stay within each
episode's [600, 2400) interval. Across 82,080 held-out node predictions,
MAE was **4.744 vehicles**, versus **5.812** for persistence. Windows overlap,
and the two test seeds provide limited independent replication. These results
do not establish accuracy for other policies or observed traffic.

See [episode metrics](results.json). Local outputs under `data/models/m18/`
include graph and DQN weights, adjacency and queue traces. This pilot is
separate from the frozen S9 paper comparisons.
