from __future__ import annotations

import json
import math
from pathlib import Path

from sqlalchemy import create_engine, text

from pipeline.merge_sources import build_and_write_outputs


SCHEMA_PATH = Path(__file__).resolve().parent.parent / "database" / "migrations" / "001_init.sql"


def apply_schema(database_url: str) -> None:
    engine = create_engine(database_url, future=True)
    sql_text = SCHEMA_PATH.read_text(encoding="utf-8")
    statements = [statement.strip() for statement in sql_text.split(";") if statement.strip()]
    with engine.begin() as connection:
        for statement in statements:
            connection.exec_driver_sql(statement)


def _truncate_tables(connection) -> None:
    for table_name in ["source_links", "solar_parks_master", "raw_elering", "raw_kotkas", "raw_ehr", "update_logs"]:
        connection.execute(text(f"TRUNCATE TABLE {table_name} RESTART IDENTITY CASCADE"))


def _sanitize_value(value):
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, dict):
        return {key: _sanitize_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    return value


def load_pipeline_outputs(database_url: str) -> None:
    result = build_and_write_outputs()
    apply_schema(database_url)
    engine = create_engine(database_url, future=True)

    raw_insert_sql = {
        "elering": text(
            """
            INSERT INTO raw_elering (
                id, name, company_name, company_registry_code, installed_capacity_mw, status,
                connection_point, commissioning_date, county, municipality, settlement,
                address, cadastral_unit, latitude, longitude, source_url, raw_payload, extracted_at, access_mode
            ) VALUES (
                :source_id, :project_name, :company_name, :company_registry_code, :installed_capacity_mw, :status_raw,
                :connection_point, :commissioning_date, :county, :municipality, :settlement,
                :address, :cadastral_unit, :latitude, :longitude, :source_url, CAST(:raw_payload AS jsonb), :extracted_at, :access_mode
            )
            """
        ),
        "kotkas": text(
            """
            INSERT INTO raw_kotkas (
                id, project_name, company_name, company_registry_code, permit_status, project_phase,
                estimated_capacity_mw, county, municipality, settlement, address, cadastral_unit,
                latitude, longitude, decision_date, source_url, document_url, raw_payload, extracted_at, access_mode
            ) VALUES (
                :source_id, :project_name, :company_name, :company_registry_code, :status_raw, :phase_raw,
                :estimated_capacity_mw, :county, :municipality, :settlement, :address, :cadastral_unit,
                :latitude, :longitude, :record_updated_at, :source_url, :document_url, CAST(:raw_payload AS jsonb), :extracted_at, :access_mode
            )
            """
        ),
        "ehr": text(
            """
            INSERT INTO raw_ehr (
                id, structure_name, company_name, company_registry_code, registry_code, permit_status,
                use_purpose, installed_capacity_mw, estimated_capacity_mw, county, municipality, settlement,
                address, cadastral_unit, latitude, longitude, permit_date, source_url, raw_payload, extracted_at, access_mode
            ) VALUES (
                :source_id, :project_name, :company_name, :company_registry_code, :registry_code, :status_raw,
                :use_purpose, :installed_capacity_mw, :estimated_capacity_mw, :county, :municipality, :settlement,
                :address, :cadastral_unit, :latitude, :longitude, :record_updated_at, :source_url, CAST(:raw_payload AS jsonb), :extracted_at, :access_mode
            )
            """
        ),
    }

    master_insert_sql = text(
        """
        INSERT INTO solar_parks_master (
            id, canonical_name, alternative_names, company_name, company_registry_code, status,
            installed_capacity_mw, estimated_capacity_mw, county, municipality, settlement,
            address, cadastral_unit, latitude, longitude, geometry,
            source_elering_id, source_kotkas_id, source_ehr_id, source_links,
            first_seen_date, last_updated_date, confidence_score, notes
        ) VALUES (
            :id, :canonical_name, CAST(:alternative_names AS jsonb), :company_name, :company_registry_code, :status,
            :installed_capacity_mw, :estimated_capacity_mw, :county, :municipality, :settlement,
            :address, :cadastral_unit, :latitude, :longitude,
            CASE
                WHEN CAST(:longitude AS DOUBLE PRECISION) IS NOT NULL AND CAST(:latitude AS DOUBLE PRECISION) IS NOT NULL
                    THEN ST_SetSRID(
                        ST_MakePoint(
                            CAST(:longitude AS DOUBLE PRECISION),
                            CAST(:latitude AS DOUBLE PRECISION)
                        ),
                        4326
                    )
                ELSE NULL
            END,
            :source_elering_id, :source_kotkas_id, :source_ehr_id, CAST(:source_links AS jsonb),
            :first_seen_date, :last_updated_date, :confidence_score, :notes
        )
        """
    )

    source_link_sql = text(
        """
        INSERT INTO source_links (
            park_id, source_type, source_id, source_url, document_url, last_seen_date, raw_table, raw_payload
        ) VALUES (
            :park_id, :source_type, :source_id, :source_url, :document_url, :last_seen_date, :raw_table, CAST(:raw_payload AS jsonb)
        )
        """
    )

    update_log_sql = text(
        """
        INSERT INTO update_logs (source_name, update_mode, record_count, notes)
        VALUES (:source_name, :update_mode, :record_count, :notes)
        """
    )

    with engine.begin() as connection:
        _truncate_tables(connection)

        for source_name, frame in result.raw_frames.items():
            for record in frame.to_dict(orient="records"):
                sanitized_record = _sanitize_value(record)
                connection.execute(
                    raw_insert_sql[source_name],
                    {
                        **sanitized_record,
                        "raw_payload": json.dumps(sanitized_record.get("raw_payload", {}), ensure_ascii=False),
                    },
                )
            connection.execute(
                update_log_sql,
                {
                    "source_name": source_name,
                    "update_mode": frame["access_mode"].iloc[0],
                    "record_count": len(frame),
                    "notes": "Mock input loaded for MVP." if bool(frame["is_mock"].iloc[0]) else "Manual public-source input loaded.",
                },
            )

        for record in result.master_frame.to_dict(orient="records"):
            sanitized_record = _sanitize_value(record)
            connection.execute(
                master_insert_sql,
                {
                    **sanitized_record,
                    "alternative_names": json.dumps(sanitized_record.get("alternative_names", []), ensure_ascii=False),
                    "source_links": json.dumps(sanitized_record.get("source_links", []), ensure_ascii=False),
                },
            )

            for source_link in sanitized_record.get("source_links", []):
                sanitized_source_link = _sanitize_value(source_link)
                connection.execute(
                    source_link_sql,
                    {
                        "park_id": sanitized_record["id"],
                        **sanitized_source_link,
                        "raw_payload": json.dumps(sanitized_source_link.get("raw_payload", {}), ensure_ascii=False),
                    },
                )


if __name__ == "__main__":
    import os

    database_url = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/solarparks")
    load_pipeline_outputs(database_url)
    print("Database load completed.")
