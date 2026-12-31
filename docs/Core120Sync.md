# Updating the Kathmandu core

The [sync command](../scripts/core120_sync.py) checks three public sources. A fresh response means that the source timestamp is recent enough for this viewer. It provides no assurance that streets, clouds or traffic currently look this way. Traffic and signal animation continue to use the synthetic SUMO replay. The cache explicitly marks observed flows, signals, closures and camera feeds unavailable.

## Run from the repository root

~~~powershell
.venv/Scripts/python scripts/core120_sync.py
.venv/Scripts/python scripts/core120_sync.py --weather
.venv/Scripts/python scripts/core120_sync.py --stage-osm
.venv/Scripts/python scripts/core120_sync.py --offline
.venv/Scripts/python -m pytest -q -p no:cacheprovider tests/test_core120_sync.py
~~~

The first command checks the regional map head and Sentinel-2 catalogue. The second also requests a weather model for non-commercial work. The third builds a separate candidate map when an update is available. Flags can be combined. Offline mode only reassesses local timestamps and never contacts a provider. Run on demand or from an existing periodic job. This project installs no background service.

| Feed | Minimum interval between requests | Maximum age | Interpretation |
|---|---:|---:|---|
| [Open-Meteo forecast](https://open-meteo.com/en/docs) | 15 minutes | 1 hour | Model estimate for one grid cell near the scene origin. Verify the [service terms](https://open-meteo.com/en/terms) before deployment. The free endpoint is for non-commercial use. Credit weather data by Open-Meteo.com, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), and identify visual transformations. |
| [Geofabrik Nepal](https://download.geofabrik.de/asia/nepal.html) | 6 hours | 48 hours | Regional extract timestamp and sequence. © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. |
| [Copernicus STAC](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) | 12 hours | 14 days | Latest acquisition among up to three returned [Sentinel-2 L2A](https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a) scenes whose bounding boxes intersect the envelope. The cloud fraction applies to the whole scene. Only metadata are requested. |

The project chose these intervals and ages for bounded use. The geographic query encloses the 120.96 km² model in longitude and latitude. The model weather request uses 27.713947° N, 85.321202° E. On 31 December 2026 the provider selected the grid cell at 27.732864° N, 85.34831° E. The 16:00 UTC sample gave 5,860 m visibility, zero rain and 34% cloud cover. The satellite query returned scene `S2C_MSIL2A_20261230T050221_N0513_R119_T45RUL_20261230T081735` with 8.39% scene cloud cover. These time-specific examples do not characterise the entire valley.

## Reading the local cache

The script atomically replaces `.ktdt_cache/core120/sync.json` at schema version 1. Each successful record stores the request URL, raw response SHA-256, source time, retrieval time, latest attempt and expiry as UTC Unix seconds. Each request has a 20-second socket timeout. An unsuccessful fetch records its error class and preserves the previous timestamp and data. A missing record has status `unavailable`. A record outside its validity window has status `stale`. A successful weather record includes visibility in metres, cloud cover in percent, temperature in °C, precipitation and rain in mm per reported interval, day indicator and WMO weather code.

Consumers must check both the status and the clock. Only use weather if `kind == "model"`, `status == "fresh"` and `valid_unix <= now < expires_unix`. A stored status remains unchanged between checks. An atmospheric rendering can use the estimate as a scenario input. Preserve the attribution and distinguish it from measurements. Do not infer local rain from the historical satellite cloud fraction or use any of these feeds to change research outcomes.

## Regional change staging

The optional step uses [pyosmium](https://docs.osmcode.org/pyosmium/latest/reference/Replication/) from the project environment. It verifies the original PBF SHA-256 or the previously staged candidate, matches the starting file's regional sequence and timestamp, downloads contiguous [Geofabrik changes](https://download.geofabrik.de/technical.html) and merges them into a separate PBF. Each attempt allows up to 40 updates, 24 MiB compressed and 160 MiB decompressed, with limits of 4 and 32 MiB per update. It requires the source file size plus 2 GiB free. Staged files accumulate on disk. Hashes detect changes after retrieval. They do not authenticate the provider independently.

On 31 December the baseline at sequence 4506 (27 November 2026, 21:21:21 UTC) advanced in a separate candidate to 4539 (30 December, 21:21:26 UTC). The 33 regional diffs took 5,040,141 bytes compressed. The full candidate scan verified 123,626 final object versions and the absence of 20,900 deleted identifiers. Of the surviving changed objects in Nepal, 7,140 had building tags and 3,852 had highway tags. Within the rectangular core envelope, 1,036 changed nodes survived. These counts include map edits and regional extraction differences. They cannot establish the number of newly built structures or closed roads.

The 415,669,114-byte candidate lives under `.ktdt_cache/core120/replication/nepal-4539.osm.pbf`. Its SHA-256 is `09f9deaec63f3173819cec8ca4a8450fdf602d47764004f2db6f02f3ac2448fc`. The sibling `manifest-4539.json` records each diff URL, size and digest. The baseline remains unchanged. Before adopting any new map, rebuild building and road geometry together in an isolated revision, inspect changed topology, restrictions, lane assignments, structures and imagery dates, rerun SUMO alignment and evaluate replay compatibility. Satellite replacement likewise needs local cloud masking, registration, coverage and licensing checks. No candidate is promoted automatically.
