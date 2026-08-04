from __future__ import annotations

from datetime import date
from typing import Any

import requests

from pipeline.config import (
    OSM_SOLAR_CACHE_PATH,
    get_live_public_source_fetch_enabled,
    get_osm_overpass_url,
    get_public_source_timeout_seconds,
)
from pipeline.public_source_utils import (
    has_solar_keyword,
    parse_power_mw,
    read_source_cache,
    source_frame_from_records,
    valid_text,
    write_source_cache,
)


OVERPASS_QUERY = """
[out:json][timeout:60];
area["ISO3166-1"="EE"]["admin_level"="2"]->.ee;
(
  nwr["power"="plant"]["plant:source"="solar"](area.ee);
  nwr["power"="generator"]["generator:source"="solar"](area.ee);
  nwr["generator:source"="solar"](area.ee);
);
out center;
"""


def _capacity_from_tags(tags: dict[str, Any]) -> float | None:
    for key in (
        "plant:output:electricity",
        "generator:output:electricity",
        "output:electricity",
        "power:output:electricity",
        "capacity",
    ):
        capacity = parse_power_mw(tags.get(key))
        if capacity is not None:
            return capacity
    return None


def _name_from_tags(tags: dict[str, Any], capacity: float | None) -> str:
    name = valid_text(tags.get("name"))
    if name:
        return name
    operator = valid_text(tags.get("operator")) or valid_text(tags.get("owner"))
    if operator:
        return f"{operator} solar park"
    if capacity:
        return f"{capacity:g} MW solar park"
    return "Solar park"


def _lat_lon(element: dict[str, Any]) -> tuple[float | None, float | None]:
    if element.get("lat") is not None and element.get("lon") is not None:
        return float(element["lat"]), float(element["lon"])
    center = element.get("center") or {}
    if center.get("lat") is not None and center.get("lon") is not None:
        return float(center["lat"]), float(center["lon"])
    return None, None


def parse_overpass_json(payload: dict[str, Any]) -> list[dict[str, Any]]:
    today = date.today().isoformat()
    records: list[dict[str, Any]] = []
    for element in payload.get("elements", []):
        tags = element.get("tags") or {}
        if tags.get("generator:source") != "solar" and tags.get("plant:source") != "solar" and not has_solar_keyword(tags):
            continue
        capacity = _capacity_from_tags(tags)
        is_plant = tags.get("power") == "plant" or tags.get("plant:source") == "solar"
        name = valid_text(tags.get("name"))
        generic_names = {"solar park", "päikesepark", "päikeseelektrijaam"}
        has_specific_name = bool(name and name.casefold() not in generic_names)
        has_owner_or_name = bool(valid_text(tags.get("operator")) or valid_text(tags.get("owner")) or has_specific_name)
        if capacity is not None and capacity < 1:
            continue
        if not is_plant and capacity is None:
            continue
        if not (has_owner_or_name or capacity is not None):
            continue
        latitude, longitude = _lat_lon(element)
        osm_type = element.get("type")
        osm_id = element.get("id")
        source_url = f"https://www.openstreetmap.org/{osm_type}/{osm_id}" if osm_type and osm_id else None
        owner = valid_text(tags.get("owner")) or valid_text(tags.get("operator"))
        records.append(
            {
                "source_type": "openstreetmap",
                "source_id": f"osm-{osm_type}-{osm_id}",
                "project_name": _name_from_tags(tags, capacity),
                "company_name": owner,
                "company_registry_code": None,
                "status": "active",
                "installed_capacity_mw": capacity,
                "estimated_capacity_mw": capacity,
                "county": None,
                "municipality": None,
                "settlement": None,
                "address": valid_text(tags.get("addr:full")) or valid_text(tags.get("addr:street")),
                "cadastral_unit": None,
                "latitude": latitude,
                "longitude": longitude,
                "source_url": source_url,
                "document_url": source_url,
                "record_updated_at": today,
                "notes": "OpenStreetMap/Overpass solar object cross-check",
                "raw_payload": {"id": osm_id, "type": osm_type, "tags": tags},
            }
        )
    return records


def _fetch_live_records() -> list[dict[str, Any]]:
    response = requests.get(
        get_osm_overpass_url(),
        params={"data": OVERPASS_QUERY},
        headers={"User-Agent": "solarParksEST/0.1"},
        timeout=get_public_source_timeout_seconds(),
    )
    response.raise_for_status()
    return parse_overpass_json(response.json())


def load_osm_solar_records():
    if not get_live_public_source_fetch_enabled():
        return read_source_cache(OSM_SOLAR_CACHE_PATH)
    try:
        records = _fetch_live_records()
    except (requests.RequestException, ValueError):
        return read_source_cache(OSM_SOLAR_CACHE_PATH)
    frame = source_frame_from_records(records)
    if not frame.empty:
        write_source_cache(OSM_SOLAR_CACHE_PATH, frame)
    return frame if not frame.empty else read_source_cache(OSM_SOLAR_CACHE_PATH)
