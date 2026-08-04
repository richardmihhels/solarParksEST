# Solar Atlas — Technical Overview

Solar Atlas is a complete local development stack for an Estonia-focused solar parks intelligence product. It includes:

- A modular Python ingestion and merge pipeline
- A PostGIS schema for raw and master records
- A FastAPI backend with filtered park and export endpoints
- A React + TypeScript map frontend
- Docker Compose for local startup

The current repository defaults to `mock` for the core connectors and reads checked-in enrichment caches, so the stack can run end-to-end without relying on external services during development. The data model, connectors, schema, and API let real public datasets replace the demo inputs incrementally.

Important coverage note:

- The exact project count varies as checked-in public cache records and source modes evolve; the default is a deterministic local demonstration, not a national inventory.
- Estonia almost certainly has far more active solar structures than the mock bundle suggests.
- The most scalable lawful path identified so far is the public EHR `avaandmed` API plus manual import of the generated CSV exports.
- Elering remains useful for grid-connected evidence, but it is not sufficient by itself to find all active parks nationwide.

Core workflow:

1. Connector layer loads source-specific data from `mock`, `manual`, or future `official` modes.
2. Normalization standardizes names, companies, capacities, statuses, and location fields.
3. Geocoding fills missing coordinates from Maa- ja Ruumiamet style reference data.
4. Deduplication clusters overlapping source records into one master park record.
5. Confidence scoring evaluates source quality and match strength.
6. The pipeline writes CSV and GeoJSON outputs and loads PostGIS tables.
7. The backend serves filters, park detail, statistics, and exports to the frontend.

Repository structure:

- `backend/` FastAPI application and container entrypoint
- `pipeline/` connectors, cleaning, deduplication, export, and DB loading
- `database/` schema and migration SQL for PostGIS
- `frontend/` React + TypeScript dashboard with Leaflet map
- `docs/` architecture, data-source, operations, and legal notes

Important:

- The checked-in mock dataset is explicitly synthetic.
- No CAPTCHA bypassing, credential automation, robots.txt evasion, or rate-limit circumvention is implemented.
- EHR now has a documented public acquisition path in `pipeline/request_ehr_reports.py`, but the API still delivers exports asynchronously by email, so the production-grade live connector remains a two-step workflow.
