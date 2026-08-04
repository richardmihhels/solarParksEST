CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS raw_elering (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    company_name TEXT,
    company_registry_code TEXT,
    installed_capacity_mw NUMERIC(12, 3),
    status TEXT,
    connection_point TEXT,
    commissioning_date DATE,
    county TEXT,
    municipality TEXT,
    settlement TEXT,
    address TEXT,
    cadastral_unit TEXT,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    source_url TEXT,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    access_mode TEXT NOT NULL DEFAULT 'mock'
);

CREATE TABLE IF NOT EXISTS raw_kotkas (
    id TEXT PRIMARY KEY,
    project_name TEXT NOT NULL,
    company_name TEXT,
    company_registry_code TEXT,
    permit_status TEXT,
    project_phase TEXT,
    estimated_capacity_mw NUMERIC(12, 3),
    county TEXT,
    municipality TEXT,
    settlement TEXT,
    address TEXT,
    cadastral_unit TEXT,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    decision_date DATE,
    source_url TEXT,
    document_url TEXT,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    access_mode TEXT NOT NULL DEFAULT 'mock'
);

CREATE TABLE IF NOT EXISTS raw_ehr (
    id TEXT PRIMARY KEY,
    structure_name TEXT NOT NULL,
    company_name TEXT,
    company_registry_code TEXT,
    registry_code TEXT,
    permit_status TEXT,
    use_purpose TEXT,
    installed_capacity_mw NUMERIC(12, 3),
    estimated_capacity_mw NUMERIC(12, 3),
    county TEXT,
    municipality TEXT,
    settlement TEXT,
    address TEXT,
    cadastral_unit TEXT,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    permit_date DATE,
    source_url TEXT,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    access_mode TEXT NOT NULL DEFAULT 'mock'
);

CREATE TABLE IF NOT EXISTS solar_parks_master (
    id TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    alternative_names JSONB NOT NULL DEFAULT '[]'::jsonb,
    company_name TEXT,
    company_registry_code TEXT,
    status TEXT NOT NULL DEFAULT 'unknown',
    installed_capacity_mw NUMERIC(12, 3),
    estimated_capacity_mw NUMERIC(12, 3),
    county TEXT,
    municipality TEXT,
    settlement TEXT,
    address TEXT,
    cadastral_unit TEXT,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    geometry geometry(Point, 4326),
    source_elering_id TEXT,
    source_kotkas_id TEXT,
    source_ehr_id TEXT,
    source_links JSONB NOT NULL DEFAULT '[]'::jsonb,
    first_seen_date DATE,
    last_updated_date DATE,
    confidence_score INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    CONSTRAINT solar_parks_status_check CHECK (
        status IN ('active', 'planned', 'permitted', 'under_construction', 'unknown')
    )
);

CREATE TABLE IF NOT EXISTS source_links (
    id BIGSERIAL PRIMARY KEY,
    park_id TEXT NOT NULL REFERENCES solar_parks_master(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    source_id TEXT NOT NULL,
    source_url TEXT,
    document_url TEXT,
    last_seen_date DATE,
    raw_table TEXT NOT NULL,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS update_logs (
    id BIGSERIAL PRIMARY KEY,
    source_name TEXT NOT NULL,
    update_mode TEXT NOT NULL,
    record_count INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_solar_parks_master_geom
    ON solar_parks_master USING GIST (geometry);

CREATE INDEX IF NOT EXISTS idx_solar_parks_master_status
    ON solar_parks_master (status);

CREATE INDEX IF NOT EXISTS idx_solar_parks_master_county
    ON solar_parks_master (county);

CREATE INDEX IF NOT EXISTS idx_solar_parks_master_municipality
    ON solar_parks_master (municipality);

CREATE INDEX IF NOT EXISTS idx_source_links_park_id
    ON source_links (park_id);
