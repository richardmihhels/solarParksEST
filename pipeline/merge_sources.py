from __future__ import annotations

import json
from typing import Any

import pandas as pd

from pipeline.config import (
    OUTPUT_CSV,
    OUTPUT_GEOJSON,
    OWNER_CANDIDATES_PATH,
    PUBLIC_MAJOR_PARKS_PATH,
    RAW_EXPORT_PATHS,
    ensure_pipeline_directories,
    get_owner_enrichment_enabled,
    get_public_major_parks_enabled,
    get_public_source_enrichment_enabled,
)
from pipeline.deduplicate import deduplicate_frame
from pipeline.ehr_connector import fetch_ehr
from pipeline.elering_connector import fetch_elering
from pipeline.export_geojson import dataframe_to_geojson
from pipeline.geocode import apply_geocoding
from pipeline.kotkas_connector import fetch_kotkas
from pipeline.maaamet_connector import MaaAmetConnector
from pipeline.models import PipelineResult
from pipeline.normalize_names import normalize_frame
from pipeline.owner_enrichment import apply_owner_enrichment
from pipeline.public_major_parks import apply_public_major_parks
from pipeline.ametlikud_teadaanded_enrich import load_ametlikud_teadaanded_records
from pipeline.osm_enrich import load_osm_solar_records
from pipeline.planning_enrich import load_planning_records
from pipeline.renewable_auction_enrich import load_renewable_auction_records
from pipeline.source_record_enrichment import apply_source_records


def build_master_dataset(source_mode: str | None = None, geocoding_mode: str | None = None) -> PipelineResult:
    ensure_pipeline_directories()

    raw_elering = fetch_elering(mode=source_mode)
    raw_kotkas = fetch_kotkas(mode=source_mode)
    raw_ehr = fetch_ehr(mode=source_mode)

    normalized_frames = [
        normalize_frame(raw_elering, "elering"),
        normalize_frame(raw_kotkas, "kotkas"),
        normalize_frame(raw_ehr, "ehr"),
    ]
    all_columns = sorted({column for frame in normalized_frames for column in frame.columns})
    combined_records: list[dict[str, Any]] = []
    for frame in normalized_frames:
        combined_records.extend(frame.reindex(columns=all_columns).to_dict(orient="records"))
    normalized = pd.DataFrame(combined_records, columns=all_columns)

    geocoded = apply_geocoding(normalized, connector=MaaAmetConnector(mode=geocoding_mode))
    master_frame = deduplicate_frame(geocoded)
    if get_owner_enrichment_enabled():
        master_frame = apply_owner_enrichment(master_frame, OWNER_CANDIDATES_PATH)
    if get_public_major_parks_enabled():
        master_frame = apply_public_major_parks(master_frame, PUBLIC_MAJOR_PARKS_PATH)
    if get_public_source_enrichment_enabled():
        public_source_frames = [
            load_renewable_auction_records(),
            load_ametlikud_teadaanded_records(),
            load_planning_records(),
            load_osm_solar_records(),
        ]
        for public_source_frame in public_source_frames:
            master_frame = apply_source_records(master_frame, public_source_frame)

    raw_frames = {
        "elering": raw_elering,
        "kotkas": raw_kotkas,
        "ehr": raw_ehr,
    }
    return PipelineResult(raw_frames=raw_frames, normalized_frame=geocoded, master_frame=master_frame)


def _prepare_export_frame(frame: pd.DataFrame) -> pd.DataFrame:
    export_frame = frame.copy()
    object_columns = ["alternative_names", "source_links"]
    for column in object_columns:
        export_frame[column] = export_frame[column].apply(lambda value: json.dumps(value, ensure_ascii=False))
    return export_frame


def write_outputs(result: PipelineResult) -> None:
    for source_name, frame in result.raw_frames.items():
        export_frame = frame.copy()
        export_frame["raw_payload"] = export_frame["raw_payload"].apply(lambda value: json.dumps(value, ensure_ascii=False))
        export_frame.to_csv(RAW_EXPORT_PATHS[source_name], index=False)

    export_master = _prepare_export_frame(result.master_frame)
    export_master.to_csv(OUTPUT_CSV, index=False)
    OUTPUT_GEOJSON.write_text(json.dumps(dataframe_to_geojson(result.master_frame), ensure_ascii=False, indent=2), encoding="utf-8")


def build_and_write_outputs(source_mode: str | None = None, geocoding_mode: str | None = None) -> PipelineResult:
    result = build_master_dataset(source_mode=source_mode, geocoding_mode=geocoding_mode)
    write_outputs(result)
    return result
