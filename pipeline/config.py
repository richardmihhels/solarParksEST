from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MOCK_DATA_DIR = DATA_DIR / "mock"
MANUAL_DATA_DIR = DATA_DIR / "manual"
EHR_REQUESTS_DIR = MANUAL_DATA_DIR / "ehr_requests"
CACHE_DIR = DATA_DIR / "cache"
EHR_OFFICIAL_CACHE_PATH = CACHE_DIR / "ehr_official_records.csv"
ELERING_OFFICIAL_CACHE_PATH = CACHE_DIR / "elering_official_records.csv"
RENEWABLE_AUCTION_CACHE_PATH = CACHE_DIR / "renewable_auction_records.csv"
AMETLIKUD_TEADAANDED_CACHE_PATH = CACHE_DIR / "ametlikud_teadaanded_records.csv"
PLANNING_RECORDS_CACHE_PATH = CACHE_DIR / "planning_records.csv"
OSM_SOLAR_CACHE_PATH = CACHE_DIR / "osm_solar_records.csv"
OWNER_CANDIDATES_PATH = DATA_DIR / "ariregister_owner_candidates.csv"
PUBLIC_MAJOR_PARKS_PATH = DATA_DIR / "public_major_parks.csv"
AMETLIKUD_TEADAANDED_URLS_PATH = MANUAL_DATA_DIR / "ametlikud_teadaanded_urls.txt"
RENEWABLE_AUCTION_URLS_PATH = MANUAL_DATA_DIR / "renewable_auction_urls.txt"

ELERING_CONNECTIONS_URL = "https://elering.ee/elektrivorguga-liitumine"
ELERING_RESULTS_URL = "https://elering.ee/tulemused"
PLANIS_WFS_URL = "https://planeeringud.ee/plank/wfs"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

OUTPUT_CSV = BASE_DIR / "solar_parks_master.csv"
OUTPUT_GEOJSON = BASE_DIR / "solar_parks_master.geojson"

RAW_EXPORT_PATHS = {
    "elering": BASE_DIR / "raw_elering_extract.csv",
    "kotkas": BASE_DIR / "raw_kotkas_extract.csv",
    "ehr": BASE_DIR / "raw_ehr_extract.csv",
}


MANUAL_SOURCE_DIRS = {
    "elering": MANUAL_DATA_DIR / "elering",
    "kotkas": MANUAL_DATA_DIR / "kotkas",
    "ehr": MANUAL_DATA_DIR / "ehr",
    "maaamet": MANUAL_DATA_DIR / "maaamet",
}


def get_source_update_mode() -> str:
    return os.getenv("SOURCE_UPDATE_MODE", "mock").strip().lower()


def get_connector_mode(source_name: str) -> str:
    env_name = f"{source_name.upper()}_SOURCE_MODE"
    value = os.getenv(env_name)
    if value is None or not value.strip():
        return get_source_update_mode()
    return value.strip().lower()


def get_geocoding_mode() -> str:
    return os.getenv("GEOCODING_MODE", "mock").strip().lower()


def get_ehr_report_email() -> str | None:
    value = os.getenv("EHR_REPORT_EMAIL", "").strip()
    return value or None


def get_ehr_cache_max_age_hours() -> int:
    value = os.getenv("EHR_CACHE_MAX_AGE_HOURS", "24").strip()
    try:
        return max(0, int(value))
    except ValueError:
        return 24


def get_owner_enrichment_min_confidence() -> int:
    value = os.getenv("OWNER_ENRICHMENT_MIN_CONFIDENCE", "90").strip()
    try:
        return max(0, min(100, int(value)))
    except ValueError:
        return 90


def get_owner_enrichment_enabled() -> bool:
    value = os.getenv("OWNER_ENRICHMENT_ENABLED", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


def get_public_major_parks_enabled() -> bool:
    value = os.getenv("PUBLIC_MAJOR_PARKS_ENABLED", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


def get_public_source_enrichment_enabled() -> bool:
    value = os.getenv("PUBLIC_SOURCE_ENRICHMENT_ENABLED", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


def get_live_public_source_fetch_enabled() -> bool:
    value = os.getenv("LIVE_PUBLIC_SOURCE_FETCH", "false").strip().lower()
    return value in {"1", "true", "yes", "on"}


def get_public_source_timeout_seconds() -> int:
    value = os.getenv("PUBLIC_SOURCE_TIMEOUT_SECONDS", "30").strip()
    try:
        return max(5, int(value))
    except ValueError:
        return 30


def get_ametlikud_teadaanded_years() -> list[int]:
    value = os.getenv("AMETLIKUD_TEADAANDED_YEARS", "").strip()
    if not value:
        return []
    years: list[int] = []
    for item in value.split(","):
        try:
            years.append(int(item.strip()))
        except ValueError:
            continue
    return sorted(set(years))


def get_planis_wfs_url() -> str:
    return os.getenv("PLANIS_WFS_URL", PLANIS_WFS_URL).strip()


def get_osm_overpass_url() -> str:
    return os.getenv("OVERPASS_URL", OVERPASS_URL).strip()


def ensure_pipeline_directories() -> None:
    MANUAL_DATA_DIR.mkdir(parents=True, exist_ok=True)
    EHR_REQUESTS_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for path in MANUAL_SOURCE_DIRS.values():
        path.mkdir(parents=True, exist_ok=True)
