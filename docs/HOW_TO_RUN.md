# How To Run

## Docker Compose

From the repository root:

```bash
docker compose up --build
```

Services:

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- PostgreSQL/PostGIS: `localhost:5432`

What happens on startup:

1. PostGIS starts.
2. The backend waits for the database.
3. The pipeline runs in `mock` mode by default.
4. Raw tables and the master table are loaded into PostgreSQL.
5. FastAPI starts.
6. The frontend loads the map and queries the backend.

## Local Python workflow

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the pipeline:

```bash
python -m pipeline.run_all
python -m pipeline.run_elering
python -m pipeline.run_kotkas
python -m pipeline.run_ehr
python -m pipeline.export_geojson
python -m pipeline.request_ehr_reports --email you@example.com
```

Run tests:

```bash
python -m unittest discover pipeline/tests
```

Start the backend after the database is available:

```bash
python -m backend.serve
```

Start the frontend:

```bash
cd frontend
npm install
npm run dev
```

## Environment variables

- `DATABASE_URL`
- `API_BASE_URL`
- `SOURCE_UPDATE_MODE`
- `ELERING_SOURCE_MODE`
- `KOTKAS_SOURCE_MODE`
- `EHR_SOURCE_MODE`
- `GEOCODING_MODE`
- `EHR_REPORT_EMAIL`

Recommended defaults are in `.env.example`.

## Mixed source modes

The pipeline now supports per-source overrides. This is useful when only EHR is available as real data.

Example:

```bash
export SOURCE_UPDATE_MODE=mock
export EHR_SOURCE_MODE=manual
python -m pipeline.run_all
```

In that setup:

- Elering stays on mock data
- KOTKAS stays on mock data
- EHR loads real public-export CSVs from `pipeline/data/manual/ehr/`

## Public EHR workflow for nationwide solar coverage

To move beyond the tiny mock dataset, use the public EHR `avaandmed` flow:

1. Prepare requests:

```bash
python -m pipeline.request_ehr_reports --email you@example.com
```

2. Submit them:

```bash
python -m pipeline.request_ehr_reports --email you@example.com --submit
```

3. Wait for the public export email and download the CSVs.
4. Place the CSVs under `pipeline/data/manual/ehr/`.
   Use filenames beginning with `eh_ehitised`, `ehitise_ruumikuju`, and `eh_tehna`.
5. Run:

```bash
EHR_SOURCE_MODE=manual python -m pipeline.run_all
```

## Output files

The pipeline writes:

- `pipeline/raw_elering_extract.csv`
- `pipeline/raw_kotkas_extract.csv`
- `pipeline/raw_ehr_extract.csv`
- `pipeline/solar_parks_master.csv`
- `pipeline/solar_parks_master.geojson`
