from __future__ import annotations

import json
import os
import re
from datetime import date
from typing import Any

import requests

from pipeline.config import (
    PLANNING_RECORDS_CACHE_PATH,
    get_live_public_source_fetch_enabled,
    get_planis_wfs_url,
    get_public_source_timeout_seconds,
)
from pipeline.public_source_utils import (
    extract_cadastral_unit,
    extract_company,
    extract_registry_code,
    has_solar_keyword,
    parse_power_mw,
    read_source_cache,
    source_frame_from_records,
    stable_source_id,
    valid_text,
    write_source_cache,
)


def _feature_text(properties: dict[str, Any]) -> str:
    return " ".join(str(value) for value in properties.values() if value is not None)


def _project_name(text: str, properties: dict[str, Any]) -> str:
    for key in ("nimetus", "pealkiri", "name", "title", "planeeringu_nimetus"):
        value = valid_text(properties.get(key))
        if value and has_solar_keyword(value):
            return value
    match = re.search(r"([A-ZÕÄÖÜa-zõäöü0-9 .'-]{2,100}päikese(?:park|elektrijaam)[^,.;\n]*)", text)
    if match:
        return re.sub(r"\s+", " ", match.group(1)).strip(" ,.;")
    return "Päikesepark"


def _status(properties: dict[str, Any]) -> str:
    combined = _feature_text(properties).casefold()
    if "kehtestatud" in combined or "kehtestamine" in combined:
        return "permitted"
    if "algatatud" in combined or "menetluses" in combined or "koostamisel" in combined:
        return "planned"
    return "planned"


def _document_url(properties: dict[str, Any]) -> str | None:
    for key in ("url", "link", "dokumendi_url", "menetluse_url", "planeeringu_url"):
        value = valid_text(properties.get(key))
        if value and value.startswith("http"):
            return value
    for value in properties.values():
        text = valid_text(value)
        if text and text.startswith("http"):
            return text
    return None


def _geometry_center(geometry: dict[str, Any] | None) -> tuple[float | None, float | None]:
    if not geometry:
        return None, None

    coordinates: list[tuple[float, float]] = []

    def collect(value: Any) -> None:
        if isinstance(value, list) and len(value) >= 2 and all(isinstance(item, (int, float)) for item in value[:2]):
            coordinates.append((float(value[1]), float(value[0])))
            return
        if isinstance(value, list):
            for item in value:
                collect(item)

    collect(geometry.get("coordinates"))
    if not coordinates:
        return None, None
    latitude = round(sum(lat for lat, _ in coordinates) / len(coordinates), 6)
    longitude = round(sum(lon for _, lon in coordinates) / len(coordinates), 6)
    return latitude, longitude


def parse_planis_geojson(payload: dict[str, Any], source_url: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for index, feature in enumerate(payload.get("features", [])):
        properties = feature.get("properties") or {}
        text = _feature_text(properties)
        if not has_solar_keyword(text):
            continue
        company_name = extract_company(text)
        latitude, longitude = _geometry_center(feature.get("geometry"))
        document_url = _document_url(properties)
        records.append(
            {
                "source_type": "planis_plank",
                "source_id": stable_source_id("PLANIS", source_url, properties.get("id") or index, text[:100]),
                "project_name": _project_name(text, properties),
                "company_name": company_name,
                "company_registry_code": extract_registry_code(text),
                "status": _status(properties),
                "installed_capacity_mw": None,
                "estimated_capacity_mw": parse_power_mw(text, require_unit=True),
                "county": valid_text(properties.get("maakond")) or valid_text(properties.get("county")),
                "municipality": (
                    valid_text(properties.get("omavalitsus"))
                    or valid_text(properties.get("kov"))
                    or valid_text(properties.get("municipality"))
                ),
                "settlement": valid_text(properties.get("asula")) or valid_text(properties.get("settlement")),
                "address": valid_text(properties.get("aadress")) or valid_text(properties.get("address")),
                "cadastral_unit": extract_cadastral_unit(text),
                "latitude": latitude,
                "longitude": longitude,
                "source_url": source_url,
                "document_url": document_url or source_url,
                "record_updated_at": today,
                "notes": "PLANIS/PLANK WFS keyword match",
                "raw_payload": properties,
            }
        )
    return records


def _configured_typenames() -> list[str]:
    value = os.getenv("PLANIS_WFS_TYPENAMES", "").strip()
    if value:
        return [item.strip() for item in value.split(",") if item.strip()]
    return []


def _discover_typenames(session: requests.Session, wfs_url: str) -> list[str]:
    response = session.get(
        wfs_url,
        params={"service": "WFS", "request": "GetCapabilities"},
        timeout=get_public_source_timeout_seconds(),
    )
    response.raise_for_status()
    names = re.findall(r"<(?:\w+:)?Name>([^<]+)</(?:\w+:)?Name>", response.text)
    return [name for name in dict.fromkeys(names) if "planeering" in name.casefold() or "plan" in name.casefold()]


def _fetch_type(session: requests.Session, wfs_url: str, type_name: str) -> list[dict[str, Any]]:
    params = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": type_name,
        "outputFormat": "application/json",
        "count": os.getenv("PLANIS_WFS_COUNT", "1000"),
    }
    response = session.get(wfs_url, params=params, timeout=get_public_source_timeout_seconds())
    response.raise_for_status()
    try:
        payload = response.json()
    except json.JSONDecodeError:
        return []
    return parse_planis_geojson(payload, response.url)


def _fetch_live_records() -> list[dict[str, Any]]:
    wfs_url = get_planis_wfs_url()
    if not wfs_url:
        return []
    session = requests.Session()
    type_names = _configured_typenames()
    if not type_names:
        try:
            type_names = _discover_typenames(session, wfs_url)
        except requests.RequestException:
            type_names = []
    records: list[dict[str, Any]] = []
    for type_name in type_names:
        try:
            records.extend(_fetch_type(session, wfs_url, type_name))
        except requests.RequestException:
            continue
    deduped = {}
    for record in records:
        deduped[(record["source_type"], record["source_id"])] = record
    return list(deduped.values())


def load_planning_records():
    if not get_live_public_source_fetch_enabled():
        return read_source_cache(PLANNING_RECORDS_CACHE_PATH)
    records = _fetch_live_records()
    frame = source_frame_from_records(records)
    write_source_cache(PLANNING_RECORDS_CACHE_PATH, frame)
    return frame
