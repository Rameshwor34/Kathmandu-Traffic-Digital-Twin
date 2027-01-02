# LICENSE_REVIEW

The repository is public. GitHub visibility and the canonical remote were
verified on 2026-12-22. Keep raw observations, Vehicles Nepal material and
unapproved PDFs out of Git. Only the eight reference IDs marked
`commit_pdf=yes` in [papers.csv](../research/literature_review/papers.csv)
are approved for inclusion. Retain the original files and attribution.
Visibility does not grant redistribution rights to third-party assets.

## Per-dataset status

| Dataset | Licence (recorded) | Status | Redistribution | Source of record |
|---|---|---|---|---|
| Nepal OSM PBF snapshot (`nepal-latest.osm.pbf`, 415,262,907 B) | ODbL (OpenStreetMap) | verified 2026-12-07 (hashes in `data/registry.yaml`) | yes, under ODbL (attribution + share-alike for derived databases) | `data/registry.yaml` (`osm_nepal_pbf`) |
| Bagmati LocalBoundaries GeoJSON (1,085,038 B) | CC BY 4.0 (Open Knowledge Nepal) | verified 2026-12-07 | yes, with attribution | `data/registry.yaml` (`bagmati_boundary_geojson`) |
| Microsoft Rocketbox avatars and animals (12 adults, 3 animals, 9 motion clips) | MIT, © 2020 Microsoft | verified 2027-01-02 from the repository's `LICENSE.md` | yes, with the licence text; source and derived meshes stay local and git-ignored | [microsoft/Microsoft-Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) |
| Vehicles Nepal images (65,038,289 B zip, 4,797 JPEG crops) | none declared upstream; all rights reserved by default | UNREVIEWED | **no** — do not commit, do not redistribute, do not publish derived data without author permission; not trained on | `data/registry.yaml` (`vehicles_nepal_images`), `datasets/metadata/vehicles-nepal.yaml` |

## Privacy

- No face or number-plate recognition, ever. Observation data is aggregate
  counts only.
- Vehicles Nepal privacy review (plate/face legibility in crops): PENDING.
  Until it is complete, the images stay git-ignored and unused.
- Any future video/street-level imagery requires a separate licence + privacy
  review before acquisition or use.

## Publication checklist (owner)

- [ ] Confirm the dataset licences above are acceptable for public release.
- [ ] Complete the Vehicles Nepal privacy review, or exclude the dataset
      permanently from any public release (it must not be redistributed).
- [ ] Confirm ODbL attribution/share-alike obligations for released network
      artifacts derived from OSM.
- [ ] Decide the repository's own licence and add it (`LICENSE` file) -
      currently none declared.

## Repository and attribution

- The default branch is `main` on the [public project](https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin).
- Desktop commits use the GitHub noreply identity. Some older commits also
  contain a personal email, including a later exception at `42dba09`.
  Existing Git objects have been preserved.
