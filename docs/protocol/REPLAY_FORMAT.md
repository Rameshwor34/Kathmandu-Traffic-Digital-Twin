# KTDT replay v1

Little-endian. Header is ASCII KTDT, uint32 version 1, uint32 UTF-8 metadata
length and the metadata JSON. Metadata contains controller, source digest,
demand, ordered signal IDs, type names, local origin in EPSG:32645 metres
and frame count. Each frame begins with float64 simulation time, uint32
vehicle count and a length-prefixed JSON object (uint32 bytes) for states,
queues and exits. Each vehicle is uint32 numeric ID, uint8 index into types,
then four float32 values (local east and north in metres, clockwise degrees
from north, speed in m/s). Position is the vehicle front. Frames are strictly
increasing, with full snapshots. The trailer is the SHA-256 of all preceding
bytes. No extrapolation. A disappearing ID leaves the scene.

The baker accepts the combined S10 JSON gzip and selects a controller.
The optional separate signals input is reserved for future data sources.
The Unity player verifies the trailer and origin before loading. The display
uses terrain height from the Unity mesh and positions each body behind the
recorded front. All trips in this dataset are simulated with synthetic demand.
