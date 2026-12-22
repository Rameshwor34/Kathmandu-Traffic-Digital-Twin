# Reference PDFs

Run `research\literature_review\fetch_papers.ps1` from the repository root to download all 40 PDFs
listed in `../papers.csv` into this folder. The script also writes `MANIFEST.csv` (size and SHA-256
of each file).

The public repository permits only the following eight PDFs. See `.gitignore` and `../papers.csv`.

| File | Licence |
|---|---|
| kusic2023.pdf | CC BY 4.0 |
| barringtonleigh2017osm.pdf | CC BY 4.0 |
| colak2016congested.pdf | CC BY 4.0 |
| noaeen2022review.pdf | CC BY 4.0 (engrXiv preprint) |
| benavoli2017bayes.pdf | CC BY 4.0 |
| osorio2019od.pdf | CC BY-NC-ND 4.0 (accepted manuscript) |
| savithramma2023hetero.pdf | CC BY-NC-ND 4.0 |
| wang2012roadusage.pdf | CC BY-NC-ND 3.0 |

The other 32 stay on your machine only. Their copyright belongs to the publishers or is not stated,
so republishing them in this public repository is not allowed. Each one is linked from `../papers.csv`
and the main README.

## Download status on 2026-12-22

Seven approved PDFs are tracked. The local collection contains 39 of 40.
The generated MANIFEST.csv stays local. All 32 personal-reading PDFs remain ignored.

Carolina Osorio's [accepted manuscript](https://web.mit.edu/osorioc/www/papers/osoODCalib.pdf)
is included unchanged under [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
The file matches the [MIT DSpace record](https://dspace.mit.edu/entities/publication/1e87faad-4e84-4714-9e1a-871d9c62cc3f)
with MD5 `950cac921701bf1fee12dccdb97cddd1`. The published article is
[Osorio (2019)](https://doi.org/10.1016/j.trb.2019.01.005).

The remaining approved paper is [Savithramma and Sumathi (2023)](https://doi.org/10.1016/j.geits.2023.100124).
The [journal page](https://www.sciopen.com/article/10.1016/j.geits.2023.100124)
was accessible but its PDF endpoint returned HTTP 502. Retry the fetch script
when available. Verify the article and licence before adding the unchanged
published PDF as `savithramma2023hetero.pdf`.
