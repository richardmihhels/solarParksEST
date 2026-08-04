from __future__ import annotations

import csv
import json
import logging
import time
import uuid
from datetime import datetime, timezone
from io import StringIO

from fastapi.encoders import jsonable_encoder
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session
from sqlalchemy import text

from backend.app.config import get_settings
from backend.app.db import get_db
from backend.app.logging_config import configure_logging
from backend.app.repositories import export_rows, get_park, get_sources_metadata, get_stats, list_parks
from backend.app.schemas import HealthResponse, ParkDetail, ParkListResponse, SourcesResponse, StatsResponse


configure_logging()
logger = logging.getLogger("solarparks.api")
settings = get_settings()

app = FastAPI(
    title="Estonian Solar Parks Intelligence API",
    description="A provenance-first API for exploring merged public solar-development evidence in Estonia.",
    version="0.2.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Server-Timing", "X-Request-ID", "X-Response-Time"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Response-Time"] = f"{duration_ms}ms"
    response.headers["Server-Timing"] = f'app;dur={duration_ms};desc="FastAPI"'
    logger.info(
        "request id=%s method=%s path=%s status=%s duration_ms=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception):
    logger.exception("unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health", response_model=HealthResponse, tags=["system"])
def health(db: Session = Depends(get_db)):
    """Verify that both the API process and its PostGIS connection are ready."""
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
        "service": app.title,
        "version": app.version,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/parks", response_model=ParkListResponse)
def parks(
    search: str | None = None,
    status: list[str] | None = Query(default=None),
    county: str | None = None,
    municipality: str | None = None,
    data_source: list[str] | None = Query(default=None),
    min_capacity: float | None = None,
    max_capacity: float | None = None,
    bbox: str | None = None,
    page: int = 1,
    page_size: int = settings.page_size_default,
    db: Session = Depends(get_db),
):
    page = max(1, page)
    page_size = min(settings.page_size_max, max(1, page_size))
    result = list_parks(
        db,
        search=search,
        status=status,
        county=county,
        municipality=municipality,
        data_source=data_source,
        min_capacity=min_capacity,
        max_capacity=max_capacity,
        bbox=bbox,
        page=page,
        page_size=page_size,
    )
    return {
        "items": result["items"],
        "page": page,
        "page_size": page_size,
        "total": result["total"],
    }


@app.get("/parks/{park_id}", response_model=ParkDetail)
def park_detail(park_id: str, db: Session = Depends(get_db)):
    park = get_park(db, park_id)
    if not park:
        raise HTTPException(status_code=404, detail="Park not found")
    return park


@app.get("/stats", response_model=StatsResponse)
def stats(db: Session = Depends(get_db)):
    return get_stats(db)


@app.get("/sources", response_model=SourcesResponse)
def sources(db: Session = Depends(get_db)):
    return get_sources_metadata(db)


@app.get("/export/csv")
def export_csv(
    search: str | None = None,
    status: list[str] | None = Query(default=None),
    county: str | None = None,
    municipality: str | None = None,
    data_source: list[str] | None = Query(default=None),
    min_capacity: float | None = None,
    max_capacity: float | None = None,
    bbox: str | None = None,
    db: Session = Depends(get_db),
):
    rows = export_rows(
        db,
        search=search,
        status=status,
        county=county,
        municipality=municipality,
        data_source=data_source,
        min_capacity=min_capacity,
        max_capacity=max_capacity,
        bbox=bbox,
    )

    buffer = StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=[
            "id",
            "canonical_name",
            "alternative_names",
            "company_name",
            "company_registry_code",
            "status",
            "installed_capacity_mw",
            "estimated_capacity_mw",
            "county",
            "municipality",
            "settlement",
            "address",
            "cadastral_unit",
            "latitude",
            "longitude",
            "source_elering_id",
            "source_kotkas_id",
            "source_ehr_id",
            "first_seen_date",
            "last_updated_date",
            "confidence_score",
            "notes",
            "source_links",
        ],
    )
    writer.writeheader()
    for row in rows:
        row["alternative_names"] = json.dumps(row.get("alternative_names", []), ensure_ascii=False)
        row["source_links"] = json.dumps(row.get("source_links", []), ensure_ascii=False)
        row.pop("geometry", None)
        writer.writerow(row)

    return PlainTextResponse(
        buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="solar_parks_export.csv"'},
    )


@app.get("/export/geojson")
def export_geojson(
    search: str | None = None,
    status: list[str] | None = Query(default=None),
    county: str | None = None,
    municipality: str | None = None,
    data_source: list[str] | None = Query(default=None),
    min_capacity: float | None = None,
    max_capacity: float | None = None,
    bbox: str | None = None,
    db: Session = Depends(get_db),
):
    rows = export_rows(
        db,
        search=search,
        status=status,
        county=county,
        municipality=municipality,
        data_source=data_source,
        min_capacity=min_capacity,
        max_capacity=max_capacity,
        bbox=bbox,
    )
    feature_collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": row.get("geometry"),
                "properties": {key: value for key, value in row.items() if key != "geometry"},
            }
            for row in rows
        ],
    }
    return JSONResponse(jsonable_encoder(feature_collection))
