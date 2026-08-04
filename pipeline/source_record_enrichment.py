from __future__ import annotations

import json
import re
from datetime import date
from typing import Any

import pandas as pd

from pipeline.confidence import compute_confidence
from pipeline.geocode import haversine_km
from pipeline.normalize_names import build_match_key, normalize_park_name, parse_capacity_mw


STANDARD_SOURCE_COLUMNS = [
    "source_type",
    "source_id",
    "project_name",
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
    "source_url",
    "document_url",
    "record_updated_at",
    "notes",
    "raw_payload",
]

STATUS_PRIORITY = {
    "active": 5,
    "under_construction": 4,
    "permitted": 3,
    "planned": 2,
    "unknown": 1,
}

GENERIC_NAME_KEYS = {
    "paikeseelektrijaam",
    "paikesejaam",
    "paikesepark",
    "solar plant",
    "solar park",
    "pv",
}

CADASTRAL_RE = re.compile(r"\b\d{5}:\d{3}:\d{4}\b")


def empty_source_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=STANDARD_SOURCE_COLUMNS)


def valid_text(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def source_capacity(value: Any) -> float | None:
    return parse_capacity_mw(value)


def parse_source_payload(value: Any) -> Any:
    if value is None:
        return {}
    if isinstance(value, (dict, list)):
        return value
    text = valid_text(value)
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _source_links(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return list(value)
    payload = parse_source_payload(value)
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []


def _cadastral_tokens(value: Any) -> set[str]:
    text = valid_text(value)
    if not text:
        return set()
    return set(CADASTRAL_RE.findall(text))


def _row_cadastral_tokens(row: pd.Series) -> set[str]:
    return _cadastral_tokens(row.get("cadastral_unit"))


def _master_cadastral_tokens(row: pd.Series) -> set[str]:
    return _cadastral_tokens(row.get("cadastral_unit"))


def _source_link(row: pd.Series) -> dict[str, Any]:
    source_type = valid_text(row.get("source_type")) or "public_source"
    payload = parse_source_payload(row.get("raw_payload"))
    if not payload:
        payload = {
            column: row.get(column)
            for column in STANDARD_SOURCE_COLUMNS
            if column not in {"raw_payload"}
        }
    return {
        "source_type": source_type,
        "source_id": valid_text(row.get("source_id")),
        "source_url": valid_text(row.get("source_url")),
        "document_url": valid_text(row.get("document_url")),
        "last_seen_date": valid_text(row.get("record_updated_at")) or date.today().isoformat(),
        "raw_table": f"public_{source_type}",
        "raw_payload": payload,
        "is_mock": False,
    }


def _source_link_exists(links: list[dict[str, Any]], link: dict[str, Any]) -> bool:
    for existing in links:
        if existing.get("source_type") != link.get("source_type"):
            continue
        source_id = existing.get("source_id")
        if source_id and source_id == link.get("source_id"):
            return True
        source_url = existing.get("source_url")
        if source_url and source_url == link.get("source_url"):
            return True
    return False


def _append_source_link(park: pd.Series, source: dict[str, Any]) -> list[dict[str, Any]]:
    links = _source_links(park.get("source_links"))
    if not _source_link_exists(links, source):
        links.append(source)
    return links


def _scoped_candidates(master: pd.DataFrame, row: pd.Series) -> pd.DataFrame:
    candidates = master.copy()
    county = valid_text(row.get("county"))
    municipality = valid_text(row.get("municipality"))
    if county and "county" in candidates:
        county_hits = candidates[candidates["county"].fillna("").eq(county)]
        if not county_hits.empty:
            candidates = county_hits
    if municipality and "municipality" in candidates:
        municipality_hits = candidates[candidates["municipality"].fillna("").eq(municipality)]
        if not municipality_hits.empty:
            candidates = municipality_hits
    return candidates


def _is_generic_name(name_key: str | None) -> bool:
    if not name_key:
        return True
    if name_key in GENERIC_NAME_KEYS:
        return True
    return len(name_key) < 5


def _match_existing_source_link(master: pd.DataFrame, row: pd.Series) -> int | None:
    link = _source_link(row)
    for index, park in master.iterrows():
        if _source_link_exists(_source_links(park.get("source_links")), link):
            return int(index)
    return None


def _match_by_cadastral(master: pd.DataFrame, row: pd.Series) -> int | None:
    tokens = _row_cadastral_tokens(row)
    if not tokens:
        return None
    hits = []
    for index, park in master.iterrows():
        if tokens.intersection(_master_cadastral_tokens(park)):
            hits.append(index)
    if len(hits) == 1:
        return int(hits[0])
    if len(hits) > 1:
        scoped = _scoped_candidates(master.loc[hits], row)
        if len(scoped) == 1:
            return int(scoped.index[0])
    return None


def _match_by_address(master: pd.DataFrame, row: pd.Series) -> int | None:
    address = valid_text(row.get("address"))
    if not address or len(address) < 5:
        return None
    address_key = address.casefold()
    candidates = _scoped_candidates(master, row)
    hits = candidates[
        candidates["address"].fillna("").str.casefold().str.contains(address_key, regex=False)
        | candidates["canonical_name"].fillna("").str.casefold().str.contains(address_key, regex=False)
    ]
    if len(hits) == 1:
        return int(hits.index[0])
    if len(hits) > 1:
        exact = hits[hits["address"].fillna("").str.casefold().eq(address_key)]
        if len(exact) == 1:
            return int(exact.index[0])
    return None


def _match_by_name(master: pd.DataFrame, row: pd.Series) -> int | None:
    name_key = build_match_key(valid_text(row.get("project_name")))
    if _is_generic_name(name_key):
        return None
    candidates = _scoped_candidates(master, row)
    hits = candidates[candidates["canonical_name"].fillna("").map(build_match_key).eq(name_key)]
    if len(hits) == 1:
        return int(hits.index[0])
    return None


def _match_by_coordinates(master: pd.DataFrame, row: pd.Series) -> int | None:
    latitude = source_capacity(row.get("latitude"))
    longitude = source_capacity(row.get("longitude"))
    if latitude is None or longitude is None:
        return None
    name_key = build_match_key(valid_text(row.get("project_name")))
    candidates = _scoped_candidates(master, row)
    hits = []
    for index, park in candidates.iterrows():
        distance = haversine_km(latitude, longitude, park.get("latitude"), park.get("longitude"))
        if distance is None or distance > 0.5:
            continue
        park_key = build_match_key(valid_text(park.get("canonical_name")))
        if _is_generic_name(name_key) or name_key == park_key:
            hits.append(index)
    if len(hits) == 1:
        return int(hits[0])
    return None


def _match_row(master: pd.DataFrame, row: pd.Series) -> int | None:
    if master.empty:
        return None
    for matcher in (
        _match_existing_source_link,
        _match_by_cadastral,
        _match_by_address,
        _match_by_name,
        _match_by_coordinates,
    ):
        index = matcher(master, row)
        if index is not None:
            return index
    return None


def _unique_slug(base_slug: str, existing_ids: set[str]) -> str:
    slug = base_slug or "solar-park"
    if slug not in existing_ids:
        return slug
    counter = 2
    while f"{slug}-{counter}" in existing_ids:
        counter += 1
    return f"{slug}-{counter}"


def _slug_for(row: pd.Series, existing_ids: set[str]) -> str:
    name = normalize_park_name(row.get("project_name")) or "Solar Park"
    municipality = valid_text(row.get("municipality")) or "estonia"
    slug_source = f"{name}-{municipality}".casefold()
    slug = "".join(ch if ch.isalnum() else "-" for ch in slug_source)
    slug = "-".join(part for part in slug.split("-") if part)
    slug = _unique_slug(slug, existing_ids)
    existing_ids.add(slug)
    return slug


def _has_creation_evidence(row: pd.Series) -> bool:
    name = valid_text(row.get("project_name"))
    if not name:
        return False
    capacity = source_capacity(row.get("installed_capacity_mw")) or source_capacity(row.get("estimated_capacity_mw"))
    has_owner = bool(valid_text(row.get("company_name")) or valid_text(row.get("company_registry_code")))
    has_location = bool(
        valid_text(row.get("cadastral_unit"))
        or valid_text(row.get("address"))
        or (valid_text(row.get("county")) and valid_text(row.get("municipality")))
        or (source_capacity(row.get("latitude")) is not None and source_capacity(row.get("longitude")) is not None)
    )
    if capacity is not None and capacity >= 1 and (has_owner or has_location):
        return True
    return has_owner and bool(_row_cadastral_tokens(row))


def _new_master_record(row: pd.Series, existing_ids: set[str]) -> dict[str, Any]:
    today = date.today().isoformat()
    installed_capacity = source_capacity(row.get("installed_capacity_mw"))
    estimated_capacity = source_capacity(row.get("estimated_capacity_mw")) or installed_capacity
    latitude = source_capacity(row.get("latitude"))
    longitude = source_capacity(row.get("longitude"))
    record = {
        "id": _slug_for(row, existing_ids),
        "canonical_name": normalize_park_name(row.get("project_name")) or valid_text(row.get("project_name")),
        "alternative_names": [],
        "company_name": valid_text(row.get("company_name")),
        "company_registry_code": valid_text(row.get("company_registry_code")),
        "status": valid_text(row.get("status")) or "unknown",
        "installed_capacity_mw": installed_capacity,
        "estimated_capacity_mw": estimated_capacity,
        "county": valid_text(row.get("county")),
        "municipality": valid_text(row.get("municipality")),
        "settlement": valid_text(row.get("settlement")),
        "address": valid_text(row.get("address")),
        "cadastral_unit": valid_text(row.get("cadastral_unit")),
        "latitude": latitude,
        "longitude": longitude,
        "geometry": f"POINT ({longitude} {latitude})" if latitude is not None and longitude is not None else None,
        "source_elering_id": None,
        "source_kotkas_id": None,
        "source_ehr_id": None,
        "source_links": [_source_link(row)],
        "first_seen_date": valid_text(row.get("record_updated_at")) or today,
        "last_updated_date": valid_text(row.get("record_updated_at")) or today,
        "confidence_score": 0,
        "notes": valid_text(row.get("notes")),
    }
    record["confidence_score"] = compute_confidence(record)
    return record


def _status(value: Any) -> str:
    return valid_text(value) or "unknown"


def _stronger_status(current: Any, candidate: Any) -> str:
    current_status = _status(current)
    candidate_status = _status(candidate)
    if STATUS_PRIORITY.get(candidate_status, 0) > STATUS_PRIORITY.get(current_status, 0):
        return candidate_status
    return current_status


def _set_if_blank(frame: pd.DataFrame, index: int, column: str, value: Any) -> None:
    text = valid_text(value)
    if text and not valid_text(frame.at[index, column]):
        frame.at[index, column] = text


def _set_capacity_if_higher(frame: pd.DataFrame, index: int, column: str, value: Any) -> None:
    capacity = source_capacity(value)
    if capacity is None:
        return
    current = source_capacity(frame.at[index, column])
    if current is None or capacity > current:
        frame.at[index, column] = capacity


def _set_coordinate_if_blank(frame: pd.DataFrame, index: int, column: str, value: Any) -> None:
    coordinate = source_capacity(value)
    if coordinate is not None and source_capacity(frame.at[index, column]) is None:
        frame.at[index, column] = coordinate


def _append_alternative_name(frame: pd.DataFrame, index: int, value: Any) -> None:
    name = valid_text(value)
    if not name:
        return
    names: list[str] = []
    existing = frame.at[index, "alternative_names"]
    if isinstance(existing, list):
        names = list(existing)
    else:
        payload = parse_source_payload(existing)
        if isinstance(payload, list):
            names = [str(item) for item in payload]
    if name not in names and name != valid_text(frame.at[index, "canonical_name"]):
        names.append(name)
    frame.at[index, "alternative_names"] = names


def _update_geometry(frame: pd.DataFrame, index: int) -> None:
    latitude = source_capacity(frame.at[index, "latitude"])
    longitude = source_capacity(frame.at[index, "longitude"])
    if latitude is not None and longitude is not None:
        frame.at[index, "geometry"] = f"POINT ({longitude} {latitude})"


def _update_existing(frame: pd.DataFrame, index: int, row: pd.Series) -> None:
    for column in ["company_name", "company_registry_code", "county", "municipality", "settlement", "address", "cadastral_unit", "notes"]:
        _set_if_blank(frame, index, column, row.get(column))
    _set_capacity_if_higher(frame, index, "installed_capacity_mw", row.get("installed_capacity_mw"))
    _set_capacity_if_higher(frame, index, "estimated_capacity_mw", row.get("estimated_capacity_mw"))
    _set_coordinate_if_blank(frame, index, "latitude", row.get("latitude"))
    _set_coordinate_if_blank(frame, index, "longitude", row.get("longitude"))
    frame.at[index, "status"] = _stronger_status(frame.at[index, "status"], row.get("status"))
    frame.at[index, "source_links"] = _append_source_link(frame.loc[index], _source_link(row))
    frame.at[index, "last_updated_date"] = valid_text(row.get("record_updated_at")) or date.today().isoformat()
    _append_alternative_name(frame, index, row.get("project_name"))
    _update_geometry(frame, index)
    frame.at[index, "confidence_score"] = compute_confidence(frame.loc[index].to_dict())


def apply_source_records(master_frame: pd.DataFrame, source_frame: pd.DataFrame) -> pd.DataFrame:
    if source_frame.empty:
        return master_frame

    records = source_frame.reindex(columns=STANDARD_SOURCE_COLUMNS)
    enriched = master_frame.copy()
    existing_ids = set(str(value) for value in enriched.get("id", pd.Series(dtype=object)).dropna())
    new_records: list[dict[str, Any]] = []

    for _, row in records.iterrows():
        index = _match_row(enriched, row)
        if index is None:
            if _has_creation_evidence(row):
                new_records.append(_new_master_record(row, existing_ids))
            continue
        _update_existing(enriched, index, row)

    if new_records:
        new_frame = pd.DataFrame(new_records)
        if enriched.empty:
            enriched = new_frame
        else:
            for column in enriched.columns:
                if column not in new_frame:
                    new_frame[column] = None
            for column in new_frame.columns:
                if column not in enriched:
                    enriched[column] = None
            columns = list(enriched.columns)
            rows = enriched.to_dict(orient="records") + new_frame.reindex(columns=columns).to_dict(orient="records")
            enriched = pd.DataFrame(rows, columns=columns)
    if enriched.empty:
        return enriched
    return enriched.sort_values(["county", "canonical_name"], na_position="last").reset_index(drop=True)
