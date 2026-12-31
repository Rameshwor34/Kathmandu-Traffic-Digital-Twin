# Comparing roof outlines at Dallu and Chakupat

The [numerical results](../research/results/explorer/survey.json) cover the usable parts of two orthophotos. The image masks fix the area of each comparison. No labels were drawn from the images. The two measured layers are OpenStreetMap and Microsoft Global ML Building Footprints.

| Site and date of photograph | Mask area | Output spacing | Shared area / union | Range after a 2 m displacement | Direction with greatest overlap at 2 m |
|---|---:|---:|---:|---:|---|
| Dallu, November 2020 | 114,442.25 m² | 25 cm | 43.71% | 39.91–46.02% | East |
| Chakupat, March 2026 | 6,706.63 m² | 5 cm | 32.23% | 27.55–36.27% | North |

One offset across the city would be hard to justify. The best of the tested directions changes between sites and disagreements remain after each shift. The two masks differ in size, date, resolution and street layout. The figures do not establish the accuracy of either source, the location of any missing buildings, or a correction to the map. The 1 m comparison across the entire core uses a different grid. See [sources and rights](Core120Sources.md).

## Inspect and reproduce

Run the [core data preparation](Core120Sources.md#reproduce-the-measurements) first. Then run the following from the root with the project Python environment. The program checks locally cached images, input hashes and the tracked summary and makes no network requests.

~~~powershell
.venv/Scripts/python scripts/core120_survey.py --folder "../KTDT Research Data/Core120"
.venv/Scripts/python -m pytest -q tests/test_core120_survey.py
~~~

The [script](../scripts/core120_survey.py) converts projected polygons to floating-point image coordinates with the origin at the top left. It rasterises each source independently at pixel centres, keeps usable pixels only and counts the intersection and union once per pixel. Four directions and three distances (0.5, 1 and 2 m) give 12 comparisons per site. Padding allows displaced polygons from outside the crop to enter. The mask and OpenStreetMap outlines remain fixed. The code saves all directions, including the worst, and clips outlines to the mask without adding edges at the crop boundary. Use `--write` only when intentionally revising the tracked summary.

Open **Aerial surveys** in the exported gallery. With both outlines off, first find a visible roof edge. Toggle one layer at a time. Check several roofs on different sides of the road and inspect open land as well as dense areas. Distinguish roof overhang, occlusion, building subdivision and possible construction changes from a coherent displacement. The two sites together account for only 0.1002% of the study rectangle. Independent control points, a dated reference sample and a reserved evaluation set are needed before changing the geometry.
