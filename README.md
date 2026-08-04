# Solar Atlas — Estonia Energy Intelligence

> A provenance-first geospatial data product that turns fragmented public records into one searchable, verifiable map of Estonian solar developments.

[![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white)](frontend/package.json)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](backend/app/main.py)
[![PostGIS](https://img.shields.io/badge/PostGIS-16-336791?logo=postgresql&logoColor=white)](database/schema.sql)
[![CI](https://github.com/richardmihhels/solarParksEST/actions/workflows/ci.yml/badge.svg)](https://github.com/richardmihhels/solarParksEST/actions/workflows/ci.yml)
[![TypeScript](https://img.shields.io/badge/TypeScript-strict-3178C6?logo=typescript&logoColor=white)](frontend/tsconfig.json)

![Solar Atlas dashboard showing live API activity, portfolio metrics, filters, and the Estonia project map](docs/solar-atlas-dashboard.png)

Solar Atlas is a full-stack portfolio project built around a real data problem: grid records, construction permits, environmental proceedings, planning documents, and company information describe the same infrastructure in very different ways.

The application ingests those records, normalizes and deduplicates them, scores the strength of the evidence, stores geospatial results in PostGIS, and serves them through a typed FastAPI + React experience.

## Why this project stands out

- **Fetching you can see.** A live network console exposes each browser request, endpoint, HTTP status, server duration, pagination count, and returned rows.
- **Race-safe search.** Filters are debounced and in-flight requests are cancelled with `AbortController`, so older responses cannot overwrite newer results.
- **Traceable by design.** A park is not just a marker: its detail drawer shows source IDs, public links, freshness, registry metadata, and confidence.
- **A real data pipeline.** Source-specific connectors feed normalization, geocoding, entity resolution, confidence scoring, CSV/GeoJSON export, and PostGIS loading.
- **Honest demo data.** Synthetic records are visibly marked, public cached records retain their provenance, and limitations are documented rather than hidden.
- **One-command startup.** Docker Compose brings up PostGIS, runs the pipeline, waits for API health, and starts the frontend.

## Try it locally

Requirements: Docker Desktop or Docker Engine with Compose.

```bash
docker compose up --build
```

Then open:

- Dashboard: [http://localhost:5173](http://localhost:5173)
- Interactive API docs: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health check: [http://localhost:8000/health](http://localhost:8000/health)

If port `8000` is already occupied, choose another backend port—the frontend is configured automatically:

```bash
BACKEND_PORT=8001 docker compose up --build
```

The default mode is deterministic and does not depend on external services. It combines small synthetic connector inputs with checked-in public-source cache files so the complete pipeline can be demonstrated safely.

To stop the stack:

```bash
docker compose down
```

Add `-v` only when you intentionally want to remove the local Postgres volume.

## A 90-second recruiter walkthrough

1. **Start at the live data pipeline.** The dashboard immediately calls `/health`, `/sources`, `/stats`, and `/parks`; the request console reports real response timings returned by FastAPI.
2. **Type into search or select a filter.** The UI waits 300 ms, cancels stale work, serializes the filter state into query parameters, and updates both the project list and map.
3. **Open a marker.** This makes a separate `GET /parks/{id}` request and loads the full evidence trail only when it is needed.
4. **Follow a source.** Source IDs, document links, dates, and demo-data labels make the record’s provenance explicit.
5. **Export the result.** The active filters carry through to the CSV and GeoJSON endpoints.
6. **Open `/docs`.** FastAPI exposes the query contract and response schemas as an interactive OpenAPI interface.

## Architecture

```mermaid
flowchart LR
    subgraph Sources[Public and controlled inputs]
        EL[Elering]
        KO[KOTKAS]
        EH[EHR]
        EN[Planning · OSM · auctions · owner data]
    end

    subgraph Pipeline[Python ingestion pipeline]
        CO[Connectors] --> NO[Normalize + geocode]
        NO --> DE[Deduplicate]
        DE --> SC[Confidence score]
        SC --> EX[CSV + GeoJSON]
    end

    EL --> CO
    KO --> CO
    EH --> CO
    EN --> CO
    SC --> PG[(PostgreSQL + PostGIS)]
    PG --> API[FastAPI REST API]
    API --> UI[React + TypeScript]
    UI --> MAP[Leaflet map + evidence drawer]
```

The browser and API expose their part of this path directly in the UI:

```text
filter change
  → 300 ms debounce
  → cancel obsolete request
  → GET /parks?status=active&county=Harju%20maakond
  → parameterized PostGIS query
  → typed JSON response + Server-Timing + request ID
  → synchronized list and map render
```

## Product features

| Surface | What it demonstrates |
| --- | --- |
| Live request console | Fetch lifecycle, response status, timing, record counts, pagination, failure states |
| Search and compound filters | URL query serialization, debouncing, cancellation, server-side filtering |
| Interactive Estonia map | PostGIS-backed coordinates, capacity-scaled markers, status legend, selected-marker focus |
| Lazy evidence drawer | Detail-on-demand fetching and source-level provenance |
| Portfolio metrics | Aggregation by capacity, confidence, freshness, and raw source coverage |
| CSV + GeoJSON exports | Reuse of active filters across analytical and geospatial formats |
| Resilient states | Skeleton loading, stale-data preservation, empty results, scoped errors, and retry |
| Responsive layout | Desktop intelligence workspace, tablet layout, and mobile evidence drawer |

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Verify the API and database connection |
| `GET` | `/parks` | Paginated search, filters, capacity range, source, and bounding box |
| `GET` | `/parks/{id}` | Full record with geometry and source links |
| `GET` | `/stats` | Portfolio totals and grouped metrics |
| `GET` | `/sources` | Source modes, freshness, record counts, and available filters |
| `GET` | `/export/csv` | Download filtered tabular data |
| `GET` | `/export/geojson` | Download a filtered GeoJSON FeatureCollection |

Example:

```bash
curl "http://localhost:8000/parks?status=active&min_capacity=5&page_size=20"
```

Every API response includes:

```text
X-Request-ID: 518d7ff5-…
X-Response-Time: 12.41ms
Server-Timing: app;dur=12.41;desc="FastAPI"
```

SQL filters use bound parameters, page sizes are capped server-side, and list results are ordered consistently by capacity and name.

## Data pipeline

Running the pipeline performs these stages:

1. Load each connector in `mock`, `manual`, or `official` mode.
2. Normalize project names, companies, statuses, capacities, and locations.
3. Enrich records with coordinates, owners, planning evidence, auctions, official notices, and OSM references when configured.
4. Cluster likely duplicates with transparent rule-based matching.
5. Build a canonical record and calculate a 0–100 evidence confidence score.
6. Write reproducible CSV and GeoJSON artifacts.
7. Load raw tables, source links, update logs, and master records into PostGIS.

Run only the file-producing pipeline:

```bash
python -m pipeline.run_all
```

Generated artifacts:

```text
pipeline/raw_elering_extract.csv
pipeline/raw_kotkas_extract.csv
pipeline/raw_ehr_extract.csv
pipeline/solar_parks_master.csv
pipeline/solar_parks_master.geojson
```

### Source modes

| Mode | Intended use |
| --- | --- |
| `mock` | Fast, repeatable local demos and tests |
| `manual` | Lawful CSV/XLSX exports supplied by the user |
| `official` | Implemented stable public endpoints or cached official responses |

Modes can be mixed by source:

```bash
SOURCE_UPDATE_MODE=mock \
EHR_SOURCE_MODE=manual \
ELERING_SOURCE_MODE=official \
python -m pipeline.run_all
```

See [Data sources](docs/DATA_SOURCES.md) for connector-level coverage and [Legal and ethical notes](docs/LEGAL_AND_ETHICAL_NOTES.md) for collection boundaries.

## Local development

### Backend and pipeline

Python 3.11+ and a running PostGIS instance are required for the API.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m backend.serve
```

### Frontend

Node.js 20+ is recommended.

```bash
cd frontend
npm ci
npm run dev
```

Set `VITE_API_BASE_URL` if the API is not running at `http://localhost:8000`.

## Verification

```bash
# Python pipeline tests
python -m unittest discover -s pipeline/tests

# TypeScript check and production bundle
cd frontend && npm run build

# Validate the Compose model
docker compose config --quiet
```

Current project checks: **22 pipeline tests passing** and a clean TypeScript production build.

## Repository map

```text
backend/        FastAPI app, SQL repositories, schemas, startup bootstrap
database/       PostGIS schema and migration
frontend/       React 19, TypeScript, Vite, React-Leaflet
pipeline/       Connectors, enrichment, entity resolution, exports, loaders
pipeline/tests/ Connector, normalization, confidence, and deduplication tests
docs/           Operations, sources, limitations, and legal notes
```

## Engineering decisions

- **Server-side filtering:** keeps one query contract for the map, result list, and exports.
- **Detail-on-demand:** the list response stays compact; full geometry and evidence load only after selection.
- **Visible network telemetry:** request behavior is part of the product experience, not confined to DevTools.
- **Parameterized SQL:** dynamic filters remain explicit while values stay bound through SQLAlchemy.
- **Deterministic default startup:** a portfolio demo should not fail because a third-party public service is slow.
- **Rules before ML:** entity-resolution and confidence decisions remain inspectable at this stage of the product.

## Scope and limitations

This is a portfolio-grade intelligence prototype, not a regulatory system or a complete national inventory. The checked-in dataset contains both synthetic demo records and cached public-source research. The UI labels mock evidence, and public data should still be revalidated before operational use.

Current known constraints include point-only map rendering, rule-based deduplication, manual/asynchronous parts of the EHR workflow, and full-table replacement during database refreshes. See [Limitations](docs/LIMITATIONS.md) for the detailed list and [How to run](docs/HOW_TO_RUN.md) for expanded operational instructions.

## License and data

The original source code is available under the [MIT License](LICENSE). Third-party public records and map data retain their original rights and terms; see [Data attribution and reuse](DATA_ATTRIBUTION.md) for details.
