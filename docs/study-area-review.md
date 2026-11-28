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
| One municipality | Historical project transcript recorded OSM relation 12394677 for Kathmandu Metropolitan City (~49.5 km²), 10535034 for Lalitpur Metropolitan City (~36.2 km²), and 7715519 for Bhaktapur Municipality (~6.6 km²). | Small, explicit scope that can be extracted and inspected independently. | These are historical transcript values, not refreshed in this review. A municipality is not the whole valley; the prior Bhaktapur sizing run found no detected traffic-signal nodes and was not a calibrated simulation. |
| Named road corridor | Can be delimited by a documented route/corridor buffer or endpoints after choosing the pilot. | Best fit for an early traffic-simulation vertical slice if it includes meaningful junctions. | No corridor, geometry, or relation has yet been selected; inventing a corridor or its area now would be premature. |

## Practical next step

Keep the research objective valley-wide, but defer valley-wide extraction. First request or locate the official KVDA/RSLUP vector boundary and record its publisher, version/date, CRS, license, checksum, and area recomputed in EPSG:32645. If that geometry is unavailable, choose a named pilot corridor and define its endpoints and buffer from a cited map or road dataset; document the pilot as a subset, not as the Valley. The three-district polygon is a defensible fallback only if explicitly labeled as that broader administrative region.

Do not infer traffic demand, road capacity, speeds, or signal timing from these boundary sources. The municipality relation IDs and areas above are historical notes from the development transcript and require refresh before use in an extraction command.
