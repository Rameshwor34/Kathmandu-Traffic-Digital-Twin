# Reference PDFs

Run `research\literature_review\fetch_papers.ps1` from the repository root to download all 40 PDFs
listed in `../papers.csv` into this folder. The script also writes `MANIFEST.csv` (size and SHA-256
of each file).

Git tracks only the 8 PDFs whose licence allows redistribution (see `.gitignore`):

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

## Download status (2026-12-18)

The first run of the script on the owner's laptop committed 4 of the 8 (kusic2023, wang2012roadusage,
noaeen2022review, benavoli2017bayes). Links that failed were then replaced with working copies of the
same papers: barringtonleigh2017osm (PLOS ONE's own PDF), colak2016congested (the published version on
UC eScholarship), tsitsokas2023mppc (arXiv), wei2019presslight and chen2020mplight (the author's site,
which moved its files). Two hosts still refuse scripted downloads, though the links are the official
free copies: osorio2019od (MIT DSpace) and savithramma2023hetero (SciOpen, the journal's own site,
returned a server error). For those two, open the link in a browser and save the file here under its
id; git will then pick it up.
