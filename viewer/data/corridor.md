# Narayanhiti North recording

Run `python scripts/export_s10.py` after the S8 build and S4 buildings extraction.
The compressed JSON is a derived visualization of synthetic SUMO demand.
The geometry incorporates © OpenStreetMap contributors, available under
[ODbL 1.0](https://www.openstreetmap.org/copyright). Building heights use
the S4 rendering estimates. The exporter checks the S8 results, network and
route hashes, replays each controller and compares full-run metrics.

Version 1 records balanced demand of 3,000 vehicles/hour, seed 201.
For each controller, frames at seconds 1800 through 1920 contain

- `vehicles` as [run-local numeric vehicle ID, x, y, heading, speed, type].
  XY are SUMO front positions in metres. Subtract the root offset for
  EPSG:32645. Heading is clockwise from north in degrees, speed in m/s.
- `states` as SUMO signal strings in root signal order, captured after each
  simulation step before the next decision. Link indices run left to right.
- `queues` as halted vehicles on the same whole approach edges as S8.
- `exits` as arrivals in the elapsed second.

Delay (seconds per scheduled vehicle) and throughput (vehicles per hour) are
from the full S8 measurement window. Buildings store height and exterior ring.
Roads contain non-internal lane shapes. The M16 binary baker can consume
the frame fields through an adapter once its contract is specified.
