# LICENSE_REVIEW

Owner: Rameshwor Poudel. The GitHub repository is PRIVATE and must stay so.
Public release is BLOCKED until the owner completes this review (dataset
licences + privacy). No asset with unknown or non-redistributable licence may
be committed or pushed; such assets are listed in `assets/MANIFEST.csv` with
`redistribution_allowed=no`.

## Per-dataset status

| Dataset | Licence (recorded) | Status | Redistribution | Source of record |
|---|---|---|---|---|
| Nepal OSM PBF snapshot (`nepal-latest.osm.pbf`, 415,262,907 B) | ODbL (OpenStreetMap) | verified 2026-12-07 (hashes in `data/registry.yaml`) | yes, under ODbL (attribution + share-alike for derived databases) | `data/registry.yaml` (`osm_nepal_pbf`) |
| Bagmati LocalBoundaries GeoJSON (1,085,038 B) | CC BY 4.0 (Open Knowledge Nepal) | verified 2026-12-07 | yes, with attribution | `data/registry.yaml` (`bagmati_boundary_geojson`) |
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
- [ ] Only then consider making the repository public. Visibility changes
      are the owner's action, never the agent's.

## GitHub account checks (owner-verified, agent reports only)

- `git config user.name` = `Rameshwor Poudel`;
  `git config user.email` = `p.rameshwarpoudel20342074@gmail.com` (verified
  in this checkout, 2026-12-10). The agent cannot verify that this address is
  linked/verified on GitHub; the owner should confirm, or switch to the
  account noreply address (`<id>+<username>@users.noreply.github.com`).
- Commits land on `main`, the default branch of the single remote `origin`
  (`https://github.com/Rameshwor34/Kathmandu-Traffic-Digital-Twin.git`).
  `https://github.com/Rameshwor34` is a profile, not a remote; never add it
  as one.
- Because the repo is private, commits appear on the profile contribution
  graph only if the owner enables "Private contributions" in GitHub profile
  settings (they then show without repo details).
