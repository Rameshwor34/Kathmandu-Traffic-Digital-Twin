# Turn demand and spillback investigation

These results describe the first movement-based hybrid, before adding
the waiting-time priority and bounding the learned action. The
[comparison](comparison.csv) calls that controller `hybrid` and its
deterministic alternative `rule`. The [run table](runs.csv) contains both.
Both used the original S8 network, 300-second waiting-time teleport
threshold, uncalibrated routes and one-second steps.

The hybrid averaged 88.48 s of delay across 180 cases. At 3,000 vehicles/h
it averaged 264.19 s with 13 measured teleport starts and 106 across
the entire simulation. The rule averaged 203.23 s there with one measured
start. Both of the rule's measured starts across all volumes involved
vehicles yielding on lane `174884532#2_0` headed for `172385226#0`
at Sama Marg. Ranking movements solely by weighted demand can leave a
small protected turn waiting while other stages repeatedly win.

## Receiving lane experiment

On the original network, the only connection from `546736547` to
`1053862210` uses lane index 1 on both edges. On the 18.95 m receiving
edge only lane 0 connects to `224839048#0`. Lane 1 serves the U-turn.
Of the first hybrid's 13 measured stress [starts](events.csv), ten
involved routes through those three edges. Route membership does not
establish where a queue started.

We tested a hypothetical connection into lane 0 instead. SUMO netconvert
rebuilt the priority junction and its internal links. The script rejects
changes outside this junction, including signal program changes. This is
an unverified network hypothesis, with the same scheduled routes and
vehicle classes in every paired case.

| Policy | Original starts | Alternative starts | Original delay (s) | Alternative delay (s) |
|---|---:|---:|---:|---:|
| Movement hybrid | 13 | 42 | 264.19 | 277.12 |
| Actuated | 9 | 49 | 251.01 | 242.80 |
| Max-pressure | 51 | 71 | 331.57 | 324.56 |

The [108 reruns](merge.csv) reject this change as a remedy. Forcing
traffic into the through lane also changes merge conflicts and speeds.
The canonical network is unchanged. Field evidence is needed to establish
actual lane use, turn priority and queue storage.
