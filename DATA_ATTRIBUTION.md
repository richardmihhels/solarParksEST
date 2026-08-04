# Data attribution and reuse

The MIT license in this repository covers the source code and original documentation. It does **not** grant additional rights over third-party source data, public records, linked documents, map tiles, or trademarks.

## Data included in the repository

| Material | Purpose | Reuse note |
| --- | --- | --- |
| `pipeline/data/mock/` | Synthetic fixtures for deterministic development and tests | Original synthetic data; covered by the repository license |
| `pipeline/data/public_major_parks.csv` | Curated project facts with source URLs | Facts are linked to their original public pages; verify the source terms before reuse |
| `pipeline/data/cache/` | Small reproducible snapshots from public sources | Retains the original source's rights, terms, and attribution requirements |
| `pipeline/data/ariregister_owner_candidates.csv` | Public company enrichment candidates | Derived from public company information; revalidate before operational use |
| `pipeline/solar_parks_master.*` | Normalized demonstration output | Mixed synthetic and public-source-derived records; not a regulatory inventory |

The large generated EHR cache and generated request envelopes are intentionally excluded from Git. They can be recreated through the documented connector workflow without publishing personal request metadata or adding a large dataset to repository history.

## Principal public sources

- Elering public connection and renewable-auction materials
- Ehitisregister (EHR) public reports and building endpoints
- KOTKAS / Keskkonnaotsuste infosüsteem public proceedings
- Ametlikud Teadaanded public notices
- PLANIS / PLANK public planning services
- OpenStreetMap and Overpass data
- Maa- ja Ruumiamet public geospatial services
- Äriregister public company information

See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) for connector URLs, acquisition methods, and field-level coverage. OpenStreetMap map tiles and data remain subject to OpenStreetMap attribution and usage policies.

## Responsible use

This repository is a portfolio prototype. Public-source records may be incomplete, stale, duplicated, or superseded. Confirm source terms, update cadence, and individual records before using the output for commercial, legal, regulatory, or investment decisions.
