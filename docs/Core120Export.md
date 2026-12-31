# Kathmandu Valley • native UHD

Open index.html for the film, stills and interactive footprint comparison. The MP4 and all nine PNGs can also be opened individually. Open the full [research project](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin) for the source code and separate signal-control study.

## What you are seeing

The 36-second film has four nine-second chapters. The cameras move through Patan and the Bagmati corridor, cross a separate 2020 drone photograph in Dallu, and finish at Narayanhiti North. Each frame came from Unity HDRP at 3840 × 2160, with temporal antialiasing and no resolution upscaling. The silent film uses 24 frames per second. It was rendered offline and encoded as H.264. The captions identify the underlying data. The screen-space movement over Dallu is a camera travelling above an orthophoto draped on terrain. It cannot reveal vertical façade detail.

The core is a 12 × 10.08 km study rectangle. At most 25 detailed 480 m building tiles are active around a focus, with terrain imagery beyond. The extent view is a terrain overview. Building colours, window patterns, trees, some surface treatments, heights and simplified vehicle bodies include estimates. The signal and vehicle frames replay synthetic SUMO demand. No live camera feed or recorded local traffic enters the film. The aerial survey masks cover only 0.1002% of the core. No visualisation establishes traffic performance, independent geographic accuracy or completeness.

## Source credits to retain with the work

- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), distributed under ODbL via Geofabrik Nepal. The pinned snapshot is dated 27 November 2026. The separate replication candidate does not change these frames.
- Contains modified Copernicus Sentinel data 2026. Produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010–2014 and (c) Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA. All rights reserved.
- [Dallu by Raj, November 2020](https://api.openaerialmap.org/meta/5fbfc070d0c51c0005eb1e02) and [Chakupat/Pulchowk by Rabi Shrestha, March 2026](https://api.openaerialmap.org/meta/6a4b7a536332d62593121542), via OpenAerialMap, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Adaptations include projection to UTM 45N, resampling, nodata masking, terrain projection, Unity lighting and camera rendering. The film includes Dallu only. The stills include both providers.
- The comparison reports aggregate results using [Microsoft Global ML Building Footprints](https://github.com/microsoft/GlobalMLBuildingFootprints), release 12 November 2026, [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/). Map disagreement can reflect coverage, acquisition dates and different ways of outlining roofs.

## Evidence

Open survey.html to compare the OpenStreetMap and Microsoft outlines directly. Switch layers independently and zoom to a visible roof. The images are dated observations. The overlap and displacement tests compare the two maps within each usable photo mask. They cannot establish the true position of a structure. The [Microsoft data licence](CDLA-Permissive-2.0.md) accompanies these extracts.

See core120.json for source provenance and the geographic checks. The 525 rows in agreement.csv show areas estimated on a 1 m grid, measured in square metres. Fly.csv and Render.csv sample Unity editor memory and system-wide NVIDIA device usage during the film and still runs. Device usage includes other processes. The checksum list covers all distributed files except itself. This directory contains no proprietary mesh or map-tile downloads.
