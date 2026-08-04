from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


SOURCE_COLUMN_MAP = {
    "elering": "source_elering_id",
    "kotkas": "source_kotkas_id",
    "ehr": "source_ehr_id",
}


def _add_in_condition(conditions: list[str], params: dict[str, Any], column: str, values: list[str], prefix: str) -> None:
    placeholders = []
    for index, value in enumerate(values):
        key = f"{prefix}_{index}"
        params[key] = value
        placeholders.append(f":{key}")
    if placeholders:
        conditions.append(f"{column} IN ({', '.join(placeholders)})")


def _build_filters(
    *,
    search: str | None = None,
    status: list[str] | None = None,
    county: str | None = None,
    municipality: str | None = None,
    data_source: list[str] | None = None,
    min_capacity: float | None = None,
    max_capacity: float | None = None,
    bbox: str | None = None,
) -> tuple[str, dict[str, Any]]:
    conditions = ["1=1"]
    params: dict[str, Any] = {}

    if search:
        params["search"] = f"%{search.casefold()}%"
        conditions.append(
            """
            (
                LOWER(canonical_name) LIKE :search
                OR LOWER(COALESCE(company_name, '')) LIKE :search
                OR LOWER(COALESCE(municipality, '')) LIKE :search
                OR LOWER(COALESCE(company_registry_code, '')) LIKE :search
            )
            """
        )

    if status:
        _add_in_condition(conditions, params, "status", status, "status")

    if county:
        params["county"] = county
        conditions.append("county = :county")

    if municipality:
        params["municipality"] = municipality
        conditions.append("municipality = :municipality")

    if min_capacity is not None:
        params["min_capacity"] = min_capacity
        conditions.append("COALESCE(installed_capacity_mw, estimated_capacity_mw, 0) >= :min_capacity")

    if max_capacity is not None:
        params["max_capacity"] = max_capacity
        conditions.append("COALESCE(installed_capacity_mw, estimated_capacity_mw, 0) <= :max_capacity")

    if data_source:
        source_conditions = []
        for index, source_name in enumerate(data_source):
            column = SOURCE_COLUMN_MAP.get(source_name)
            if column:
                key = f"source_{index}"
                params[key] = source_name
                source_conditions.append(f"{column} IS NOT NULL")
        if source_conditions:
            conditions.append("(" + " OR ".join(source_conditions) + ")")

    if bbox:
        west, south, east, north = [float(value.strip()) for value in bbox.split(",")]
        params.update({"west": west, "south": south, "east": east, "north": north})
        conditions.append(
            "geometry && ST_MakeEnvelope(:west, :south, :east, :north, 4326)"
        )

    return " AND ".join(conditions), params


def _park_summary_select() -> str:
    return """
        SELECT
            id,
            canonical_name,
            company_name,
            status,
            installed_capacity_mw,
            estimated_capacity_mw,
            county,
            municipality,
            settlement,
            latitude,
            longitude,
            confidence_score,
            last_updated_date,
            source_elering_id,
            source_kotkas_id,
            source_ehr_id
        FROM solar_parks_master
    """


def list_parks(
    session: Session,
    *,
    search: str | None = None,
    status: list[str] | None = None,
    county: str | None = None,
    municipality: str | None = None,
    data_source: list[str] | None = None,
    min_capacity: float | None = None,
    max_capacity: float | None = None,
    bbox: str | None = None,
    page: int = 1,
    page_size: int = 50,
) -> dict[str, Any]:
    where_clause, params = _build_filters(
        search=search,
        status=status,
        county=county,
        municipality=municipality,
        data_source=data_source,
        min_capacity=min_capacity,
        max_capacity=max_capacity,
        bbox=bbox,
    )
    params.update({"limit": page_size, "offset": (page - 1) * page_size})

    total = session.execute(
        text(f"SELECT COUNT(*) FROM solar_parks_master WHERE {where_clause}"),
        params,
    ).scalar_one()

    items = session.execute(
        text(
            f"""
            {_park_summary_select()}
            WHERE {where_clause}
            ORDER BY COALESCE(installed_capacity_mw, estimated_capacity_mw, 0) DESC, canonical_name
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    return {"items": [dict(row) for row in items], "total": total}


def get_park(session: Session, park_id: str) -> dict[str, Any] | None:
    row = session.execute(
        text(
            """
            SELECT
                id,
                canonical_name,
                alternative_names,
                company_name,
                company_registry_code,
                status,
                installed_capacity_mw,
                estimated_capacity_mw,
                county,
                municipality,
                settlement,
                address,
                cadastral_unit,
                latitude,
                longitude,
                ST_AsGeoJSON(geometry) AS geometry_geojson,
                source_elering_id,
                source_kotkas_id,
                source_ehr_id,
                source_links,
                first_seen_date,
                last_updated_date,
                confidence_score,
                notes
            FROM solar_parks_master
            WHERE id = :park_id
            """
        ),
        {"park_id": park_id},
    ).mappings().first()

    if not row:
        return None

    park = dict(row)
    park["geometry"] = json.loads(park.pop("geometry_geojson")) if park.get("geometry_geojson") else None
    return park


def get_stats(session: Session) -> dict[str, Any]:
    totals = session.execute(
        text(
            """
            SELECT
                COUNT(*) AS total_known_parks,
                COALESCE(SUM(COALESCE(installed_capacity_mw, estimated_capacity_mw, 0)), 0) AS total_known_mw,
                COALESCE(AVG(confidence_score), 0) AS average_confidence_score,
                MAX(last_updated_date) AS latest_update_date
            FROM solar_parks_master
            """
        )
    ).mappings().one()

    by_county = session.execute(
        text(
            """
            SELECT county, COALESCE(SUM(COALESCE(installed_capacity_mw, estimated_capacity_mw, 0)), 0) AS total_mw
            FROM solar_parks_master
            WHERE county IS NOT NULL
            GROUP BY county
            ORDER BY total_mw DESC, county
            """
        )
    ).mappings().all()

    by_status = session.execute(
        text(
            """
            SELECT status, COUNT(*) AS total_projects
            FROM solar_parks_master
            GROUP BY status
            ORDER BY total_projects DESC, status
            """
        )
    ).mappings().all()

    return {
        **dict(totals),
        "mw_by_county": [dict(row) for row in by_county],
        "parks_by_status": [dict(row) for row in by_status],
    }


def get_sources_metadata(session: Session) -> dict[str, Any]:
    source_rows = session.execute(
        text(
            """
            SELECT
                source_name AS name,
                update_mode AS access_mode,
                record_count,
                MAX(finished_at::date) AS last_update,
                CASE
                    WHEN update_mode = 'mock' THEN 'Mock public-schema placeholder connector. Replace with approved official or manual imports.'
                    WHEN update_mode = 'manual' THEN 'Manual public-source import loaded.'
                    WHEN source_name = 'ehr' THEN 'Official public EHR connector loaded from county search and building detail endpoints.'
                    WHEN source_name = 'elering' THEN 'Official public Elering workbook data loaded.'
                    ELSE 'Official public-source connector loaded.'
                END AS access_notes
            FROM update_logs
            GROUP BY source_name, update_mode, record_count
            ORDER BY source_name
            """
        )
    ).mappings().all()

    counties = session.execute(
        text("SELECT DISTINCT county FROM solar_parks_master WHERE county IS NOT NULL ORDER BY county")
    ).scalars().all()
    municipalities = session.execute(
        text("SELECT DISTINCT municipality FROM solar_parks_master WHERE municipality IS NOT NULL ORDER BY municipality")
    ).scalars().all()
    freshness = session.execute(text("SELECT MAX(last_updated_date) FROM solar_parks_master")).scalar_one()

    return {
        "data_freshness": freshness,
        "sources": [dict(row) for row in source_rows],
        "available_filters": {
            "statuses": ["active", "planned", "permitted", "under_construction", "unknown"],
            "counties": counties,
            "municipalities": municipalities,
            "data_sources": ["elering", "kotkas", "ehr"],
        },
    }


def export_rows(
    session: Session,
    *,
    search: str | None = None,
    status: list[str] | None = None,
    county: str | None = None,
    municipality: str | None = None,
    data_source: list[str] | None = None,
    min_capacity: float | None = None,
    max_capacity: float | None = None,
    bbox: str | None = None,
) -> list[dict[str, Any]]:
    where_clause, params = _build_filters(
        search=search,
        status=status,
        county=county,
        municipality=municipality,
        data_source=data_source,
        min_capacity=min_capacity,
        max_capacity=max_capacity,
        bbox=bbox,
    )
    rows = session.execute(
        text(
            f"""
            SELECT
                id,
                canonical_name,
                alternative_names,
                company_name,
                company_registry_code,
                status,
                installed_capacity_mw,
                estimated_capacity_mw,
                county,
                municipality,
                settlement,
                address,
                cadastral_unit,
                latitude,
                longitude,
                ST_AsGeoJSON(geometry) AS geometry_geojson,
                source_elering_id,
                source_kotkas_id,
                source_ehr_id,
                source_links,
                first_seen_date,
                last_updated_date,
                confidence_score,
                notes
            FROM solar_parks_master
            WHERE {where_clause}
            ORDER BY canonical_name
            """
        ),
        params,
    ).mappings().all()

    exported = []
    for row in rows:
        record = dict(row)
        record["geometry"] = json.loads(record.pop("geometry_geojson")) if record.get("geometry_geojson") else None
        exported.append(record)
    return exported
