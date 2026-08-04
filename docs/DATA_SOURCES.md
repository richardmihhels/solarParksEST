# Data Sources

## Source strategy

The MVP separates source ingestion from normalization and merge logic. Each connector supports:

- `mock`: synthetic records that match the final schema
- `manual`: user-provided CSV import from a lawful public export or download
- `official`: direct ingestion from a stable public API or downloadable public endpoint when implemented

Additional public-source enrichers can add owner, capacity, geometry, or source-link evidence after the core Elering/KOTKAS/EHR merge. They are enabled by default in cached/manual mode and fetch live public web sources only when `LIVE_PUBLIC_SOURCE_FETCH=true`.

## 1. Elering production modules

Target use:

- Identify active or grid-connected solar generation assets
- Contribute operator, installed capacity, connection point, and commissioning evidence

MVP implementation:

- `pipeline/elering_connector.py`
- `mock` mode implemented
- `manual` mode supported via `pipeline/data/manual/elering_manual.csv`
- `manual` mode also accepts CSV/XLSX files under `pipeline/data/manual/elering/`
- `official` mode scrapes the public Elering connection page, downloads linked XLSX workbooks, parses all sheets, filters solar rows, and caches records in `pipeline/data/cache/elering_official_records.csv`

Official public XLSX sources:

- `Võrguga liituvate tootjate andmed`: connection applications, offers, and contracts
- `Võrguga ühendatud tootmismoodulite andmed`: connected generation modules

Expected manual CSV schema:

- `source_id`
- `name`
- `owner_operator`
- `company_registry_code`
- `installed_capacity_mw`
- `connection_point`
- `status`
- `commissioning_date`
- `county`
- `municipality`
- `settlement`
- `address`
- `cadastral_unit`
- `latitude`
- `longitude`
- `source_url`

## 2. Renewable auction results

Target use:

- Add planned 1MW+ solar parks from renewable auction result tables and legal PDFs
- Capture owner/company name, registry code, planned capacity, source document, and cadastral units when present

Implementation:

- `pipeline/renewable_auction_enrich.py`
- Reads cached records from `pipeline/data/cache/renewable_auction_records.csv`
- With `LIVE_PUBLIC_SOURCE_FETCH=true`, fetches Elering auction result pages and linked PDF/XLSX/HTML documents
- Optional seed URLs can be added to `pipeline/data/manual/renewable_auction_urls.txt`

Output is applied as public source links with `source_type=renewable_auction`.

## 3. KOTKAS / Keskkonnaotsuste infosüsteem

Target use:

- Identify planned, under-review, permitted, or under-construction solar developments
- Provide permit status, timelines, municipality, and document links

MVP implementation:

- `pipeline/kotkas_connector.py`
- `mock` mode implemented
- `manual` mode supported via `pipeline/data/manual/kotkas_manual.csv`
- `official` mode intentionally raises `NotImplementedError`

Expected manual CSV schema:

- `source_id`
- `project_name`
- `company_name`
- `company_registry_code`
- `proceeding_status`
- `project_phase`
- `estimated_capacity_mw`
- `county`
- `municipality`
- `settlement`
- `address`
- `cadastral_unit`
- `latitude`
- `longitude`
- `decision_date`
- `source_url`
- `document_url`

## 4. Ehitisregister / EHR

Target use:

- Capture built or permitted solar structures
- Add structure-level evidence such as permit status, registry identifiers, and address data

MVP implementation:

- `pipeline/ehr_connector.py`
- `mock` mode implemented
- `manual` mode supports either:
  - legacy `pipeline/data/manual/ehr_manual.csv`
  - public EHR export CSVs under `pipeline/data/manual/ehr/`
- `official` mode is still asynchronous, but a lawful request helper now exists:
  - `python -m pipeline.request_ehr_reports --email you@example.com`
  - `python -m pipeline.request_ehr_reports --email you@example.com --submit`

Validated public access path:

- Public API base: `https://livekluster.ehr.ee/api/av/v1`
- Public report list: `GET /alus/reports`
- Public schema for `eh_ehitised`: `GET /reports/eh_ehitised`
- Public classifier list for usage purposes: `GET /params/kaos`
- Public classifier list for statuses: `GET /params/ehseisund`

Key EHR solar identifiers confirmed from the public API:

- `kaos=23026` -> `Päikeseelektrijaama rajatis`
- `seisund=EHITIS_SEISUND_OLEMA` -> existing / active structure
- `tkood=23102` -> `Võimsus (kW)` in technical data exports

Recommended public EHR export set for broad active-park coverage:

- `eh_ehitised` for registry code, status, use purpose, county code, municipality code, and address
- `ehitise_ruumikuju` for centroid coordinates and geometry
- `eh_tehna` filtered to `tkood=23102` for installed power

Recommended request filters:

- `kaos=23026`
- `rajatis_hoone=R`
- `seisund=EHITIS_SEISUND_OLEMA` for active parks only
- optional `county=<EHAK code>` to partition large jobs safely

Expected manual CSV schema:

- `source_id`
- `structure_name`
- `company_name`
- `company_registry_code`
- `registry_code`
- `permit_status`
- `use_purpose`
- `installed_capacity_mw`
- `estimated_capacity_mw`
- `county`
- `municipality`
- `settlement`
- `address`
- `cadastral_unit`
- `latitude`
- `longitude`
- `permit_date`
- `source_url`

## 5. Ametlikud Teadaanded

Target use:

- Find planning and environmental-impact notices that mention solar parks
- Extract owner/company names, registry codes, capacities, cadastral units, and document URLs when the notice text contains them

Implementation:

- `pipeline/ametlikud_teadaanded_enrich.py`
- Reads cached records from `pipeline/data/cache/ametlikud_teadaanded_records.csv`
- With `LIVE_PUBLIC_SOURCE_FETCH=true`, queries Ametlikud Teadaanded URI XML endpoints for configured years and notice categories
- Configure years with `AMETLIKUD_TEADAANDED_YEARS=2024,2025,2026`
- Optional seed notice or aggregate URLs can be added to `pipeline/data/manual/ametlikud_teadaanded_urls.txt`

Output is applied as public source links with `source_type=ametlikud_teadaanded`.

## 6. PLANIS / PLANK

Target use:

- Add planning boundary metadata and document links for planned solar parks
- Cross-check planning status and geometry against cadastral/address evidence

Implementation:

- `pipeline/planning_enrich.py`
- Reads cached records from `pipeline/data/cache/planning_records.csv`
- Uses the public PLANIS/PLANK WFS endpoint `https://planeeringud.ee/plank/wfs`
- With `LIVE_PUBLIC_SOURCE_FETCH=true`, discovers WFS feature type names from capabilities unless `PLANIS_WFS_TYPENAMES` is set
- Limit fetch size with `PLANIS_WFS_COUNT`

Output is applied as public source links with `source_type=planis_plank`.

## 7. OpenStreetMap / Overpass

Target use:

- Geometry and operator cross-check for mapped solar plants
- Not treated as primary legal truth

Implementation:

- `pipeline/osm_enrich.py`
- Reads cached records from `pipeline/data/cache/osm_solar_records.csv`
- With `LIVE_PUBLIC_SOURCE_FETCH=true`, queries Overpass for Estonia `power=plant/generator` solar objects
- Override endpoint with `OVERPASS_URL`

Output is applied as public source links with `source_type=openstreetmap`.

## 8. Curated public major parks

Target use:

- Keep high-confidence public operator/EPC/news source rows for named 1MW+ parks
- Fill owner and capacity gaps that official registries do not expose directly

Implementation:

- `pipeline/public_major_parks.py`
- Reads `pipeline/data/public_major_parks.csv`
- Disable with `PUBLIC_MAJOR_PARKS_ENABLED=false`

## 9. Maa- ja Ruumiamet / geoportal

Target use:

- Fill or validate coordinates
- Resolve cadastral units
- Support boundary enrichments and parcel-level validation in a future version

MVP implementation:

- `pipeline/maaamet_connector.py`
- `mock` reference lookup implemented
- `manual` reference CSV supported via `pipeline/data/manual/maaamet_reference.csv`
- `official` mode intentionally raises `NotImplementedError`

Current reference CSV schema:

- `address`
- `municipality`
- `cadastral_unit`
- `latitude`
- `longitude`
- `county`
- `settlement`

## 10. Äriregister open data

Target use:

- Enrich likely owner/operator company names and registry codes when direct source records do not provide them
- Match conservatively from public company basic data using address, cadastral/address text, and solar-company name tokens

MVP implementation:

- `pipeline/ariregister_enrich.py` creates `pipeline/data/ariregister_owner_candidates.csv` for human review
- `pipeline/owner_enrichment.py` applies only high-confidence, unambiguous candidate rows to the master dataset
- Automatic owner enrichment can be disabled with `OWNER_ENRICHMENT_ENABLED=false`
- Minimum automatic match confidence defaults to `90` and can be changed with `OWNER_ENRICHMENT_MIN_CONFIDENCE`

Recommended public input:

- e-Äriregister open data `Ettevõtja rekvisiidid: Lihtandmed` CSV
- The file includes company name, registry code, status, and address fields useful for matching

Recommended process:

1. Download the current public basic-data CSV from e-Äriregister open data after accepting its license terms.
2. Generate candidates:
   - `python -m pipeline.ariregister_enrich --ariregister /path/to/ettevotja_rekvisiidid__lihtandmed.csv`
3. Review ambiguous rows in `pipeline/data/ariregister_owner_candidates.csv`.
4. Run the pipeline. Unique candidate rows at or above the confidence threshold are applied automatically.

## Manual import process

Use `manual` mode when a source has no stable public API or when the official public export needs human review before ingestion.

Recommended process:

1. Download the public export or copy the public tabular data manually.
2. Save it under `pipeline/data/manual/` using the connector-specific filename.
3. Map its columns to the documented schema.
4. Set `SOURCE_UPDATE_MODE=manual`.
5. Run `python -m pipeline.run_all`.
6. Review generated `pipeline/solar_parks_master.csv` and `pipeline/solar_parks_master.geojson`.

For EHR specifically, the recommended process is:

1. Build or submit requests with `python -m pipeline.request_ehr_reports --email you@example.com`.
2. Submit for real with `--submit` once the payload looks correct.
3. Download the emailed CSV exports and place them in `pipeline/data/manual/ehr/` with filenames beginning:
   - `eh_ehitised`
   - `ehitise_ruumikuju`
   - `eh_tehna`
4. Set `EHR_SOURCE_MODE=manual`.
5. Leave other sources on `mock` or `manual` as needed via per-source env vars.
6. Run `python -m pipeline.run_all`.

## Live free-source refresh

Use this when you want to refresh every implemented free public source that can be pulled without paid keys:

```bash
ELERING_SOURCE_MODE=official \
EHR_SOURCE_MODE=official \
EHR_CACHE_MAX_AGE_HOURS=1000 \
LIVE_PUBLIC_SOURCE_FETCH=true \
AMETLIKUD_TEADAANDED_YEARS=2024,2025,2026 \
python -m pipeline.run_all
```

The live enrichers write cache CSVs under `pipeline/data/cache/`. Later local runs can omit `LIVE_PUBLIC_SOURCE_FETCH=true` and still reuse the last successful public-source pull.
