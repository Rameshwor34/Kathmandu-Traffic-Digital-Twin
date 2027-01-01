# Five structures at three Kathmandu landmarks

The [heritage mesh generator](../unity/KTDT-HDRP/Assets/Core120Heritage.cs) replaces five generic extrusions in the local 3D view. The three principal models use the centres in the existing [regional landmarks](../unity/KTDT/Assets/KtdtRuntime/ValleyLandmarks.cs). Two smaller shrines use the mapped outlines at the eastern approach to Swayambhu. The geometry is an architectural interpretation for orientation. The source polygons, height estimates, footprint agreement, lane surfaces and simulation results stay unchanged.

## What the geometry represents

| Site | Mapped and published evidence | Interpretation in the viewer |
|---|---|---|
| Boudhanath | The [Kathmandu Metropolitan City heritage entry](https://kathmandu.gov.np/en/heritages/019e5d13-7031-7ac3-9f54-de6f470897f5) reports a 36 m dome diameter. The [Encyclopedia of Buddhist Arts](https://www.fgstranslation.org/EBA/searchDisplay.php?entryNum=03794000) describes a 36 m overall height, three terraces, lotus ornament, 108 niches, eyes facing four ways and a 13-tier spire. | The lower platform follows the 20 mapped corners. Upper setbacks, stair rise, niche reliefs, flags, ornament and colours are estimated. The model stops at the mapped platform. It cannot represent the full precinct. |
| Swayambhu | The hilltop setting is described by the [Nepal Tourism Board](https://ntb.gov.np/en/swayambhunath). The [stupa description](https://www.lonelyplanet.com/points-of-interest/swayambhunath-stupa/1432708) identifies its dome, four faces and 13 tiers. | A smaller dome, circular bands, stepped spire and shorter radial flag runs distinguish it from Boudhanath. The mapped outline is approximately 26.8 m across. The vertical profile is estimated. |
| Two eastern shrines at Swayambhu | The [Kathmandu Valley World Heritage Property report](https://whc.unesco.org/document/180606#page=147) describes paired shikharas at the head of the eastern stairway. Each of the two nearby outlines has a 17 m OSM height tag. | The two positions correspond to the north and south sides of the approach. The model uses tapered white profiles with stepped bases and finials at 17 m above each model base. The correspondence to individual shrines, plan orientation and ornament remain interpretive. The stairs are outside this reconstruction. |
| Dharahara | The [Nepal government visitor information](https://dharahara.gov.np/) gives 82 m above ground including the finial, and a 2.5 m viewing deck at the 20th floor. | The model represents the modern tower. Its base follows the approximate mapped shaft diameter. A tapered white shaft carries arched openings, mouldings, a balcony, rails, a column ring, a dome and a finial. The external bands are visual groupings and cannot establish floor count. |

The Boudhanath base sits 2.95 m below the central elevation sample. The central GLO-30 cell is at about 1,335.52 m while the perimeter samples range from 1,331.67 to 1,333.50 m. The display uses a base datum near the middle of those perimeter elevations. This local adjustment reduces the risk of a floating base on the coarse surface. It is not a surveyed elevation.

The original height tags are 4 m at Boudhanath, 12 m at the main Swayambhu stupa and 51 m at Dharahara. The three displayed profiles use separate estimates or published dimensions. A mapped outline may describe only part of a monument. The ledger preserves the tags for reproducibility. The two shrine base elevations of 102.333 and 100.072 m in local coordinates follow the original roof elevations minus the 17 m tags.

## Projection and replacement checks

Centres use the same WGS 84 / UTM zone 45N grid as [the core](Core120.md). To convert a local point to projected metres, add 334488.94 to x and 3066643.29 to z. The table reports the representative model centre, which may differ from a polygon centroid or interior point.

| Site | Local x, z in m | Tile | OSM area ID | Original wall segments / roof triangles | Farthest selected vertex / nearest unselected vertex in m |
|---|---:|---:|---:|---:|---:|
| Boudhanath | 4031.2, 780.6 | 145 | 113376590 | 20 / 18 | 48.980 / 49.534 |
| Swayambhu | −3036.6, 150.9 | 155 | 402447414 | 25 / 23 | 13.485 / 15.694 |
| North shrine | −3017.932, 156.596 | 155 | 230753246 | 19 / 17 | 4.094 / 4.881 |
| South shrine | −3027.641, 131.610 | 155 | 511505742 | 19 / 17 | 4.426 / 4.952 |
| Dharahara | −911.1, −1472.5 | 260 | 2826386542 | 19 / 17 | 7.744 / 14.594 |

The pinned [building tiles](Core120Sources.md) have no feature identifier per triangle. The renderer therefore filters by tile ID and distance to the model centre. In table order, the radii are 49.2, 14, 4.4, 4.64 and 8 m. The [mask checks](../tests/test_core120_heritage.py) compare the three file digests against the tile manifest and the ledger digest against the published report. All five selected wall sets form closed rings containing the corresponding ledger points. They cover 102 wall segments and 92 roof triangles. Every face has all its vertices on the same side of the relevant boundary. Boudhanath's hard-coded offsets matched the baked perimeter to within 2 mm. These tests describe correspondence to the digital map. They do not measure physical accuracy.

Run `python -m pytest -q tests/test_core120_heritage.py` from the repository root. The local data checks skip if the tile manifest is missing. The centre, radius and tile assignment checks run even without the bake.

All geometry for a site shares one mesh with indexed submeshes for its finishes. Loading a building tile creates its landmark and unloading that tile releases its mesh. The two orthophoto modes display no synthetic landmarks. Previously exported movies and stills remain historical captures.

Before using a revised map, check the ledger for each area ID, confirm the corresponding tile and outline, and repeat the per-vertex and neighbour checks. The south shrine and Boudhanath masks have only 0.31 and 0.33 m clearance to the nearest other wall vertex in their respective tiles. A changed footprint can invalidate a filter. The assumptions about colours, roof profiles, cloth, ornament, balconies and windows require independent reference photography before an architectural comparison.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0, from the pinned Geofabrik Nepal extract. See the [source audit](Core120Sources.md) for elevation and imagery credits.
