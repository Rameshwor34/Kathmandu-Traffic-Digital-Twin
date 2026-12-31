# What can we verify in Kathmandu’s 120.96 km² core?

[Source manifest and measured results](../research/results/explorer/core120.json) · [Core setup](Core120.md) · [Regional viewer](M20-M21.md)

**The core is a reconstruction with two small aerial surveys.** The usable drone imagery covers 121,148.88 m², or **0.1002%** of the study rectangle. Most of the buildings use estimated heights. The regional SUMO replay supplies simulated traffic. Its 48 signal IDs and 124 head records belong to the regional file. The [four-junction paper](../research/paper/README.md) uses a separate experimental design.

## What the geometry supports

The study rectangle runs from (328665, 3059895) to (340665, 3069975) m in WGS 84 / UTM zone 45N (EPSG:32645). It covers 25 columns and 21 rows of 480 m squares. Numbering starts at zero in the northwest and advances east. The local origin is (334488.94, 3066643.29) m. The municipal boundary and this rectangle differ.

| Question | Result | How to read it |
|---|---|---|
| How many buildings are present? | 253,057 OSM source geometries of at least 1 m² intersected the boundary. 252,801 had their centroid inside. Clipping and splitting retained 253,046 polygon parts of at least 1 m² in 517 tiles. | The counts use different units. A single building can have several polygon parts. Eight cells have no footprint area in either comparison layer. |
| How often is height known? | Among the centroids, 209 had a positive parsed height, 14,054 had levels, 67 had both and 238,605 had neither. | A tag documents what a mapper recorded. Its presence does not certify a ground measurement. |
| Which height inputs reached Unity? | 209 parts used the height tag, 13,994 used three metres per storey, 237,308 used the median of a group of similar houses and 1,535 used defaults. | The [bake](../scripts/bake_core120.py) clips heights to 1–120 m. It uses the highest sampled base elevation when placing the roof. Colours, window repetition and other undocumented details are illustrative. |
| How well does the estimate work? | On 9,070 held-out houses the mean absolute error was 0.815 storeys for the group median and 1.207 for sampling one donor. For the 67 records with both tags, three metres per level differed from the height tag by 6.621 m on average in absolute value. | The first comparison evaluates storeys on tagged houses. The second compares two attributes from the same map. Neither estimates vertical accuracy against surveyed heights. |

For the [five-fold test](../scripts/core120_data.py), 1 km cells receive fold `(column + 2 × row) mod 5` counting from the southwest. The code masks that fold’s level tags across the regional source before constructing donor pools. It retains footprint geometry throughout. The [pools](../scripts/house_styles.py) group houses by footprint area and local built density. The test covers houses with 1 to fewer than 20 mapped levels. Adjacent blocks may fall in different folds. Untagged buildings may differ systematically. The median was chosen after this comparison, so an independent test is still needed.

## Where the two footprint sources disagree

The [comparison script](../scripts/core120_compare.py) rasterised each source separately on the same one-metre grid. A pixel counts once per source, even where polygons overlap. The two [Microsoft tiles](https://github.com/microsoft/GlobalMLBuildingFootprints) from the 12 November 2026 release contained 134,458 intersecting records and **zero positive heights** in the core. They were used for comparison only.

| Area measure | Result |
|---|---:|
| OSM footprint area | 25.790 km² |
| Microsoft footprint area | 32.987 km² |
| Intersection / union | 16.211 / 42.565 km² |
| Area intersection divided by union | 0.38086 |
| Fraction of OSM area also in Microsoft | 62.86% |
| Fraction of Microsoft area also in OSM | 49.15% |

In the 517 cells with a nonempty union, median overlap was 0.364 and 19 cells fell below 0.10. **Tile 392** at northwest corner (336825, 3062775) had 58,423 m² in OSM and zero in Microsoft. **Tile 209** had the largest area of disagreement at 100,414 m². These are candidates for inspection against dated independent imagery. Differences can arise from capture dates, segmentation of connected roofs, georegistration and omissions in either source. The overlap fractions cannot establish completeness or identify which polygons to add.

## What the road check measures

For the subsequent full comparison see [assigned lanes and asphalt gaps](Core120Lanes.md). For the two drone sites see [roof outlines and shifts](Core120Survey.md).

The [regional replay](../research/results/explorer/regional.json) was filtered to 133,237 vehicle positions across 121 frames. The check subtracts SUMO’s network offset, then the local UTM origin. Every ten simulation seconds, it measures the shortest plan distance to a centreline inferred from opposite edges of the displayed asphalt quadrilaterals. Across 14,301 sampled positions the median was **1.599 m** and the 95th percentile **2.504 m**. **98.965%** were within 5 m. Positions can repeat across frames and the nearest segment can belong to another lane or road. Both models use OSM, so the result checks internal consistency. It gives no independent test of lane allocation, driving behaviour or signal timing.

## Inputs and attribution

The [manifest](../research/results/explorer/core120.json) records source links, timestamps, hashes, extents, pixel spacing and the comparison grid. The 31 December 2026 audit verified all 517 tile hashes, reconciled the feature ledger with the height totals, and compared the 525 raster rows to the pooled sums. Original download dates for the inherited OSM and terrain files remain unknown. The [asset registry](../assets/MANIFEST.csv) distinguishes the pinned file from the changing download URL.

| Layer | Coverage and processing | Credit and source terms |
|---|---|---|
| Buildings, roads and other mapped objects | [Geofabrik Nepal](https://download.geofabrik.de/asia/nepal.html), snapshot timestamp 27 November 2026. The models use projected vector features. Missing widths and finishes require assumptions. | © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. Check database redistribution obligations before publishing new extracts. |
| Elevation | [Copernicus GLO-30](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) sampled bilinearly on a 30 m grid with EGM2008 orthometric heights. Rendering subtracts 1,300 m. Structures and vegetation can raise the surface. | [Copernicus DEM licence](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf). Preserve the modification notice in the manifest with exported views. |
| Regional RGB | [Sentinel-2 L2A](https://registry.opendata.aws/sentinel-2-l2a-cogs/), 45RUL, 30 November and 20 December 2026, processed at 10 m. A source pixel can cover several roofs or a complete narrow street. | Contains modified Copernicus Sentinel data 2026. [Legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). |
| [Chakupat/Pulchowk](https://api.openaerialmap.org/meta/6a4b7a536332d62593121542) | 9 March 2026 UTC. Nominal ground sample distance 1.251 cm, prepared at 5 cm. Usable area 6,706.63 m². | Rabi Shrestha via [OpenAerialMap](https://openaerialmap.org/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| [Dallu](https://api.openaerialmap.org/meta/5fbfc070d0c51c0005eb1e02) | 25–26 November 2020 UTC. Nominal ground sample distance 4.466 cm, prepared at 25 cm. Usable area 114,442.25 m². | Raj via OpenAerialMap, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). |
| Microsoft footprint comparison | Nepal quadkeys 123131221 and 123131223. Source and OSM geometries are repaired as needed before rasterisation. The release date does not identify imagery capture dates. | Microsoft, [CDLA Permissive 2.0](https://cdla.dev/permissive-2-0/). Supply the agreement text with shared source data. |

Both aerial products were reprojected into the local grid using average resampling. Mask values below 250 of 255 were discarded. The viewer drapes them over terrain with synthetic buildings hidden. Preserve provider credit, licence link and the modification description when showing the images. The dates, resolution and masks differ. Pixel spacing alone cannot establish positional accuracy. The imagery cannot supply street façades or contemporary traffic counts.

## Additional sources checked

- **Local evidence.** The [Kathmandu Metropolitan City portal](https://gis.kathmandu.gov.np/) lists a drone orthophoto. The [municipal project report](https://metronews.kathmandu.gov.np/news/detail/1709670114) describes a separate building and street survey. The [National Geoportal](https://nationalgeoportal.gov.np/) and [Department of Survey](https://dos.gov.np/nepal-map/) are potential routes to authoritative layers. No explicit reuse grant for a complete core orthophoto, municipal building export or LiDAR point cloud was verified. No restricted tiles were extracted.
- **Modelled buildings.** [Google Open Buildings](https://sites.research.google/gr/open-buildings/) and its [2.5D temporal product](https://sites.research.google/gr/open-buildings/temporal/) are candidates for comparison. The latter includes Nepal and reports about 4 m effective resolution on a 50 cm grid. Its published height error was evaluated elsewhere. [Overture buildings](https://docs.overturemaps.org/guides/buildings/) includes OSM, so a local check must first identify shared sources.
- **Terrain and land use.** [NASA SRTM](https://www.usgs.gov/centers/eros/science/usgs-eros-archive-digital-elevation-shuttle-radar-topography-mission-srtm-1) and [JAXA AW3D30](https://www.eorc.jaxa.jp/ALOS/en/dataset/aw3d30/data/aw3d30v3.2_product_e_e1.2.pdf) offer alternative elevation checks. The [OpenTopography catalogue](https://portal.opentopography.org/datasets) search did not establish complete Kathmandu LiDAR coverage. [Sentinel-1](https://documentation.dataspace.copernicus.eu/Data/SentinelMissions/Sentinel1.html), [ESA WorldCover](https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200) and [Dynamic World](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1) could help flag area changes for review. They cannot directly determine windows or lane widths.
- **Street and 3D imagery.** No scene data were imported from [Mapillary](https://www.mapillary.com/developer), [KartaView](https://kartaview.org/landing), [Google 3D Tiles](https://developers.google.com/maps/documentation/tile/3d-tiles) or [Cesium ion](https://cesium.com/learn/ion/content-usage-and-attribution-guide/). A streamed layer would require checking local coverage, access, attribution and [permitted use](https://developers.google.com/maps/documentation/tile/policies). The installed Cesium georeference alone provides no imagery.

## Reproduce the measurements

Use the [regional prerequisites](M20-M21.md) and matching hashes. Run these commands from the repository root with the project Python environment. The first and third commands download the four pinned external files if absent. Use a separate empty directory for a fresh acquisition.

~~~powershell
python scripts/core120_data.py --copy-to "../KTDT Research Data/Core120"
python scripts/bake_core120.py
python scripts/core120_compare.py "../KTDT Research Data/Core120"
~~~

Inspect `.ktdt_cache/core120/audit.json`, `tiles.json`, `features.csv`, `agreement.json` and `agreement.csv`. Compare counts and numeric results before comparing binary hashes across different geospatial library versions. The published JSON contains aggregate values and checksums. The photographs, complete polygon ledgers and individual vehicle trajectories stay local.
