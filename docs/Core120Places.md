# Finding places in the Kathmandu core

The offline map has **78 curated destinations and 1,948 distinct street labels**. Its 2,026 records include 545 with a Devanagari name, including 48 of the curated destinations. The list covers stupas, temples, squares, museums, parks, markets, schools and universities, transit facilities and neighbourhoods. A destination marks a location in the model. The list does not imply that every destination has an individually modelled building.

## Read the map

The amber loop follows the major trunk roads. Lighter streets show primary and secondary routes, with quieter grey-blue lines for smaller roads. Turquoise channels trace mapped waterways. Green areas indicate mapped vegetation and recreation land. Fine blue-grey marks indicate the projected roofs from the core tile bake. The colours and line widths are chosen for readability. They convey neither speed nor capacity. The map has no labels baked into the texture.

The map is north up. It covers the [core rectangle](Core120.md) in EPSG 32645 from 328665 to 340665 m east and from 3059895 to 3069975 m north. Its 1500 × 1260 pixels represent 8 m per pixel. To place a symbol at local scene point `(x,z)`, use `u = (x + 5823.94) / 8` and `v = (3331.71 - z) / 8` from the upper left. Source land masks have 5 m pixels stored south up. The renderer reverses those rows before cropping and resampling.

## What a search result means

The [builder](../scripts/core120_places.py) uses the [pinned Nepal OpenStreetMap extract](Core120Sources.md), with source snapshot 27 November 2026, and the existing local geographic assets. A curated feature has a specific node or way ID. For point features we retain the projected location. For closed areas we use a representative interior point. For a road we use the midpoint along a clipped named way. The record's `distance` is a suggested camera distance in metres.

English names come from mapped English or printable Latin labels. Several well-known places have additional search spellings. Boudhanath uses the local spelling from adjacent OSM way 56688296, identified separately in its record. The original source can be inspected by appending the record's `osm` value to `https://www.openstreetmap.org/`. Devanagari text is included in the data where available. Display depends on font and shaping support in the client.

Street search includes named ways from the existing mapped-road set that intersect the rectangle over at least one metre. It excludes unnamed segments, ways without a usable ASCII label and names found only on relations. Case-insensitive matches collapse to one result at the longest named way segment. This may hide unrelated streets with the same name. The point may be on a different segment from the one a visitor intended. Routing uses a separate simulation graph. A map point cannot establish that a road is open to a particular vehicle or that a building entrance is accessible.

## Regenerate and check

Prepare the [regional data](M20-M21.md) and [core bake](Core120Sources.md#reproduce-the-measurements) first. Run the following in the repository root with the local project environment.

~~~powershell
.venv/Scripts/python scripts/core120_places.py
.venv/Scripts/python -m pytest -q -p no:cacheprovider tests/test_core120_places.py
~~~

The first command verifies the PBF checksum from the asset registry before collecting named nodes and ways. It checks the local roads, objects, land cover, channels, tile index and every occupied roof tile. It uses no external map service. The optional `--reuse-candidates` flag skips the PBF scan and reads a previously generated local table tagged with the same PBF hash. Use the full command after changing the source or extraction code.

The export directory is `.ktdt_cache/core120`. The map image is `map.png`, and `places.json` contains the Unity-compatible `places` array, geographic transform, provider credit, source hashes and map digest. On the study system the image SHA-256 was `d21132b6b0929330ac5c163ab6b59aafe0f967bcfa8c4edbeb708f944b378d45`. Different image encoders may change PNG bytes.

Map and search data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License 1.0. Keep attribution visible and check the licence before redistributing a derived database.
