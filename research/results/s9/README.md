# S9 · Sensitivity to SUMO's waiting-time rule

The lowest-delay controller stayed the same in all six high-demand scenarios.
The size of the delay changed substantially for some plans. These are
uncalibrated simulations on synthetic routes. [Design and commands](../../methodology/s9.md)

## Where vehicles teleported

All 201 positive S8 runs reproduced the original measurements. For each
run the count of warnings in [600, 2400) matched TraCI. The [event table](events.csv)
groups starts by controller, scenario, lane, downstream junction and ten-minute
interval. Internal edges carry the label `internal`. A vehicle can appear repeatedly.

| SUMO reason | Starts | Interpretation |
|---|---:|---|
| Jam | 1,058 | The next edge had no space |
| Yield | 325 | A vehicle waiting for priority traffic found no gap |
| Wrong lane | 56 | The current lane lacked the planned connection |

Of 1,439 starts, 913 occurred in the final ten minutes of measurement.
The coordinated and uncoordinated fixed plans contributed 778 and 560 respectively.
A continuous chain of four lanes on edges `171215516#0`, `171215516#1`,
`172138201#0` and `172138201#1` accounted for 598 jams, all in lane index 1.
The location of a blocked vehicle can be upstream of the bottleneck.

[Route checks](wrong_lane.csv) found an alternative connected lane on the same
edge for all 56 wrong-lane starts. In 30 cases vehicles on `1053862210_1`
needed `224839048#0`. The model connects that lane only to the reverse edge.
Another 20 on `546736547_0` needed the turn from lane 1 into `1053862210`.
These two lane assignments warrant site checks. The logs cannot establish
whether lane markings or simulated lane changing explain the events.
[SUMO warning definitions](https://sumo.dlr.de/docs/Simulation/Why_Vehicles_are_teleporting.html)

## Paired sensitivity

All 360 matched reruns had zero measurement-window starts with the waiting
timeout disabled. The table shows the mean delay of the leader in seconds
per scheduled vehicle. The last column counts how often that controller
remained first after omitting each of the twelve seeds, in the same order as
the delay columns.

| Pattern | veh/h | Leader | 300 s | Disabled | Leave-one-out wins |
|---|---:|---|---:|---:|---:|
| Balanced | 2,500 | Actuated | 72.82 | 72.82 | 12 / 12 |
| North–south | 2,500 | Actuated | 78.53 | 78.53 | 12 / 12 |
| To centre | 2,500 | Max-pressure | 92.97 | 92.80 | 12 / 12 |
| Balanced | 3,000 | Webster | 213.94 | 213.94 | 11 / 10 |
| North–south | 3,000 | Actuated | 245.85 | 244.97 | 12 / 12 |
| To centre | 3,000 | Actuated | 286.99 | 288.88 | 12 / 12 |

Only the fixed plans exchanged ranks, fourth and fifth under centre-bound
demand at 2,500 veh/h. At 3,000 balanced, uncoordinated fixed-time delay
rose by 50.72 s (paired 95% interval 15.71 to 101.78), while throughput
fell by 74.5 veh/h. Across all 360 runs, incomplete scheduled trips rose
from 49,610 to 52,357, including vehicles unable to enter. Each controller
at 3,000 veh/h exceeded the growth threshold on at least one seed under
both rules. Compare these finite-horizon estimates with that censoring in mind.

[Seed pairs](pairs.csv) · [Controller estimates](sensitivity.csv) · [Checksums](manifest.json)

Changes are disabled minus default. The intervals use 10,000 paired seed
resamples with NumPy seed 901 and are pointwise. The reruns change the entire
hour, including events outside the measurement window. The design estimates
the effect of a simulator setting, without isolating individual events.
