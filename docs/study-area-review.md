# Study-area scope review

Reviewed: 2026-11-28

## Finding

“Kathmandu Valley” does not resolve to a single, reproducible polygon from the project materials currently checked in. Keep the network config at `not_selected` until a boundary dataset and its intended scope are pinned.

The Kathmandu Valley Development Authority's *Support to Develop Risk Sensitive Land Use Plan and Building Bye-Laws of Kathmandu Valley* describes Kathmandu Valley as **654.7 km²** in one section, covering all of Bhaktapur, about 85% of Kathmandu, and about half of Lalitpur. The same report later gives **721.87 km²** in its physical-environment section. That is enough to establish that published definitions differ; it is not enough to reconstruct a boundary polygon or decide which definition the traffic study needs. [KVDA RSLUP report](https://www.kvda.gov.np/uploads/form/RSLUP%20of%20KV.pdf)

A Government of Nepal air-quality action-plan report describes the valley agglomeration as all three districts—Kathmandu, Lalitpur, and Bhaktapur—at **899 km²**. This is a broader administrative approximation and should not be conflated with the KVDA planning boundary. [Government air-quality action plan](https://doenv.gov.np/progressfiles/Final-Report-on-AQM-Action-Plan-2017-42479-32168-1663670175.pdf)

Open Knowledge Nepal's LocalBoundaries service publishes current administrative boundary layers in GIS formats under CC BY 4.0. Those can support municipal or district pilot boundaries with attribution, but administrative units do not by themselves recreate the non-administrative KVDA valley boundary. [LocalBoundaries dataset and license](https://localboundries.oknp.org/)

Nepal's National Geoportal is the Survey Department's public spatial-data catalog and supports dataset metadata, map viewing, and downloads. Its public access page says download requires login; this review did not authenticate, request protected data, or identify a downloadable KVDA boundary layer in its catalog. [National Geoportal](https://www.nationalgeoportal.gov.np/)

## Candidate scopes

| Candidate | Evidence available | Strength | Limitation / decision |
|---|---|---|---|
| KVDA planning boundary | KVDA report documents the boundary concept and differing reported areas (654.7 and 721.87 km²); the Survey Department Geoportal is a possible metadata/data discovery route. | Closest match to the project's stated Kathmandu Valley scope. | No downloadable vector boundary has been identified. The Geoportal indicates login is required for downloads; availability and terms remain unverified. |
| Three whole districts | Government report gives 899 km² for the Kathmandu, Lalitpur, and Bhaktapur district agglomeration. | Simple to define with current district polygons. | Extends beyond the physical/planning valley in places; substantially larger than a compact pilot. Label as “three-district region,” not simply “the valley.” |
| Kathmandu Metropolitan City municipal pilot | LocalBoundaries' Bagmati GeoJSON has 124 features, is in OGC:CRS84, and is licensed CC BY 4.0. Retrieved 2026-11-28 (1,085,038 bytes; SHA-256 `f09aff92d41f0f0038136c30750722b054621a79e5519235699ee5add57c20ec`). The Kathmandu feature area computes to **49.475 km²** after reprojection to EPSG:32645. OSM API relation 12394677 currently identifies Kathmandu Metropolitan City. | An explicit, bounded urban municipality suitable for the first graph QA attempt. The checksum-pinned source polygon and extraction script are in the project. | It is one municipality, not the whole valley. It is about 7.6 times the 6.54 km² Bhaktapur sizing-test extent, so it may be slower. The first OSMnx graph query stalled and was stopped without a result; road graph size and signal coverage remain unknown. |
| Bhaktapur Municipality sizing area | Historical project extraction used OSM relation 7715519 and ~6.6 km². The current LocalBoundaries snapshot computes to **6.540 km²** for the municipality. | Already provides a small graph-format and extraction-time reference (824 nodes, 2,320 directed edges in the historical run). | The historical graph found no traffic-signal nodes and was not a calibrated simulation. It may be too small for the intended urban traffic-control slice. |
| Named road corridor | Can be delimited by a documented route/corridor buffer or endpoints after choosing the pilot. | Best fit for an early traffic-simulation vertical slice if it includes meaningful junctions. | No corridor, geometry, or relation has yet been selected; inventing a corridor or its area now would be premature. |

## Practical next step

Keep the research objective valley-wide, but defer valley-wide extraction. The working config currently pins Kathmandu Metropolitan City as the first graph QA pilot, explicitly not the full Valley. The open dataset snapshot and area calculation are recorded in `datasets/metadata/kathmandu-metropolitan-pilot.yaml`; the selected polygon is extracted by `scripts/extract_osm_pilot.py`. Once one bounded road graph is available, reassess whether a smaller named corridor is a better simulation slice. Continue searching for the official KVDA/RSLUP vector boundary before making any Valley-wide claim.

Do not infer traffic demand, road capacity, speeds, or signal timing from these boundary sources. The current OSM API check confirmed relation 12394677's English name only; it did not validate geometry equality with the LocalBoundaries polygon. The Lalitpur and Bhaktapur relation IDs in the earlier transcript remain historical and must be refreshed before use in extraction commands.

## Pilot as stage toward full valley (approved 2026-12-08)

The Kathmandu Metropolitan City municipal pilot (~49.475 km², `bagmati.geojson`, CC BY 4.0) is approved as the first study area. It is a stage toward the full Kathmandu Valley, not a substitute for it. The AOI is parameterized in `configs/network/network.yaml` (`study_area.boundary.path`, `geometry_crs: OGC:CRS84`, `buffer_metres`) so nothing downstream hardcodes KMC.

## Non-blocking task: locate full-Kathmandu-Valley boundary

Status: open, non-blocking. No downloadable KVDA/RSLUP vector boundary has been identified. Candidate sources to investigate:
- KVDA RSLUP report documents the valley concept and differing areas (654.7 km² and 721.87 km²) but does not publish a downloadable vector polygon.
- Nepal National Geoportal (Survey Department) supports dataset metadata and map viewing; download indicates login is required; availability and terms unverified.
- Open Knowledge Nepal LocalBoundaries supports municipal/district boundaries under CC BY 4.0 but administrative units do not recreate the non-administrative KVDA valley boundary.

No download will be attempted without a separate GATE approval (section 8). When a boundary polygon is located, it will be added to `data/registry.yaml` and the AOI config updated before any valley-wide extraction.
