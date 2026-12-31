# Kathmandu Valley in native 4K

Open index.html in the exported folder. Use the arrow keys to browse or select **Valley map** to zoom into the north-up plates. Each original PNG contains 3840 × 2160 pixels rendered by Unity 2022.3.62f3 Universal Render Pipeline (URP) at scale 1 with 4× MSAA requested. The separate HDRP core has its own outputs.

The desktop Explorer streams detailed buildings, pavements, traffic and street furniture near the camera. An opaque pass draws the remaining visible building envelopes and road surfaces from the regional binary records. They add no collisions, trips or network capacity. The two overhead sheets span 40.32 × 36.48 km with 8.88 km of overlap. At 10.5 m per pixel individual features can occupy less than one pixel. The capture checks the union of tile IDs sent for drawing. It cannot detect features missing from OpenStreetMap.

The inventory includes 556,638 mapped building features and 7,581.65 km of selected roads. Of these buildings 298 had explicit heights, 18,764 used levels times three metres, 533,651 used storeys inferred from similar houses and 3,925 used class or global defaults. Colours, details, traffic and landmark models are illustrative. The separate UAV observations are absent from these views.

## Regenerate on Windows

Use [the local regional data](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin/blob/main/docs/M20-M21.md). In Play mode in the Explorer scene, select **KTDT → 4K → Enable regional detail in Play mode**, wait for nearby tiles, then **Capture current view**. The extra GPU buffers use about 278 MB. This editor option leaves the player and web viewer unchanged.

To generate every view use a graphics-capable session, close the project in the editor and run Unity 2022.3.62f3 with the arguments below from the root. Leave the GPU active and let the method exit on completion.

~~~text
-batchmode -force-d3d11 -projectPath unity/KTDT -executeMethod Ktdt.Editor.Valley4K.Run -logFile .ktdt_cache/valley-uhd.log
~~~

Then run `./scripts/Export-Valley4K.ps1 -Destination '../KTDT Valley 4K'` in PowerShell. Choose a new directory for each export. Check coverage.txt and SHA256SUMS.txt alongside the images.

## Credit with exported views

- © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
- Municipal boundaries from Open Knowledge Nepal, CC BY 4.0.
- Contains modified Copernicus Sentinel data 2026.
- Produced using Copernicus WorldDEM-30 (c) DLR e.V. 2010–2014 and (c) Airbus Defence and Space GmbH 2014–2018 provided under COPERNICUS by the European Union and ESA. All rights reserved.
