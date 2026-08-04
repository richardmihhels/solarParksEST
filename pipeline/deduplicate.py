from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import Any

import pandas as pd

from pipeline.confidence import compute_confidence
from pipeline.geocode import haversine_km


SOURCE_PRIORITY = {
    "elering": 4,
    "ehr": 3,
    "kotkas": 2,
}

STATUS_PRIORITY = {
    "active": 5,
    "under_construction": 4,
    "permitted": 3,
    "planned": 2,
    "unknown": 1,
}


@dataclass
class UnionFind:
    parent: list[int]

    @classmethod
    def create(cls, size: int) -> "UnionFind":
        return cls(parent=list(range(size)))

    def find(self, item: int) -> int:
        if self.parent[item] != item:
            self.parent[item] = self.find(self.parent[item])
        return self.parent[item]

    def union(self, left: int, right: int) -> None:
        left_root = self.find(left)
        right_root = self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


def _string_similarity(left: str | None, right: str | None) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def _capacity_value(record: dict[str, Any]) -> float | None:
    return record.get("installed_capacity_mw") or record.get("estimated_capacity_mw")


def _similar_capacity(left: dict[str, Any], right: dict[str, Any]) -> bool:
    capacity_left = _capacity_value(left)
    capacity_right = _capacity_value(right)
    if capacity_left is None or capacity_right is None:
        return False
    tolerance = max(1.0, max(capacity_left, capacity_right) * 0.1)
    return abs(capacity_left - capacity_right) <= tolerance


def dedupe_match_score(left: dict[str, Any], right: dict[str, Any]) -> float:
    score = 0.0

    if left.get("company_registry_code") and left.get("company_registry_code") == right.get("company_registry_code"):
        score += 24

    name_ratio = _string_similarity(left.get("name_key"), right.get("name_key"))
    score += name_ratio * 30

    company_ratio = _string_similarity(left.get("company_key"), right.get("company_key"))
    score += company_ratio * 14

    if left.get("municipality") and left.get("municipality") == right.get("municipality"):
        score += 8
    if left.get("county") and left.get("county") == right.get("county"):
        score += 4
    if left.get("address_key") and left.get("address_key") == right.get("address_key"):
        score += 12
    if left.get("cadastral_unit") and left.get("cadastral_unit") == right.get("cadastral_unit"):
        score += 15

    distance_km = haversine_km(
        left.get("latitude"),
        left.get("longitude"),
        right.get("latitude"),
        right.get("longitude"),
    )
    if distance_km is not None:
        if distance_km <= 0.5:
            score += 15
        elif distance_km <= 2:
            score += 8

    if _similar_capacity(left, right):
        score += 10

    if left.get("raw_name") and right.get("raw_name"):
        lower_left = str(left["raw_name"]).casefold()
        lower_right = str(right["raw_name"]).casefold()
        if lower_left in lower_right or lower_right in lower_left:
            score += 5

    return score


def should_merge(left: dict[str, Any], right: dict[str, Any]) -> bool:
    if left.get("source") == right.get("source"):
        left_id = left.get("source_id")
        right_id = right.get("source_id")
        return bool(left_id and right_id and left_id == right_id)
    return dedupe_match_score(left, right) >= 52


def _best_record(records: list[dict[str, Any]]) -> dict[str, Any]:
    def sort_key(record: dict[str, Any]) -> tuple[Any, ...]:
        return (
            SOURCE_PRIORITY.get(record.get("source"), 0),
            record.get("latitude") is not None,
            record.get("installed_capacity_mw") is not None,
            len(record.get("project_name") or ""),
        )

    return sorted(records, key=sort_key, reverse=True)[0]


def _pick_best_value(records: list[dict[str, Any]], field: str) -> Any:
    for record in sorted(records, key=lambda row: SOURCE_PRIORITY.get(row.get("source"), 0), reverse=True):
        value = record.get(field)
        if value is None:
            continue
        if isinstance(value, list) and not value:
            continue
        if value == "":
            continue
        return value
    return None


def _pick_status(records: list[dict[str, Any]]) -> str:
    statuses = [record.get("status", "unknown") for record in records]
    return sorted(statuses, key=lambda status: STATUS_PRIORITY.get(status, 0), reverse=True)[0]


def _unique_slug(records: list[dict[str, Any]], counter: dict[str, int]) -> str:
    best = _best_record(records)
    slug_source = "-".join(
        part
        for part in [
            str(best.get("project_name") or "park").casefold(),
            str(best.get("municipality") or "estonia").casefold(),
        ]
    )
    slug = "".join(ch if ch.isalnum() else "-" for ch in slug_source)
    slug = "-".join(part for part in slug.split("-") if part)
    counter[slug] += 1
    return slug if counter[slug] == 1 else f"{slug}-{counter[slug]}"


def _aggregate_coordinates(records: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    best = _best_record(records)
    if best.get("latitude") is not None and best.get("longitude") is not None:
        return float(best["latitude"]), float(best["longitude"])
    coordinates = [(record["latitude"], record["longitude"]) for record in records if record.get("latitude") is not None and record.get("longitude") is not None]
    if not coordinates:
        return None, None
    latitude = round(sum(lat for lat, _ in coordinates) / len(coordinates), 6)
    longitude = round(sum(lon for _, lon in coordinates) / len(coordinates), 6)
    return latitude, longitude


def _dates(records: list[dict[str, Any]]) -> tuple[str, str]:
    dates = sorted(str(record["record_updated_at"]) for record in records if record.get("record_updated_at"))
    if not dates:
        today = date.today().isoformat()
        return today, today
    return dates[0], dates[-1]


def merge_record_cluster(records: list[dict[str, Any]], slug_counter: dict[str, int]) -> dict[str, Any]:
    best = _best_record(records)
    first_seen_date, last_updated_date = _dates(records)
    latitude, longitude = _aggregate_coordinates(records)

    alternative_names = sorted({record.get("raw_name") for record in records if record.get("raw_name")})
    installed_capacity = max(
        (record.get("installed_capacity_mw") for record in records if record.get("installed_capacity_mw") is not None),
        default=None,
    )
    estimated_capacity = max(
        (
            record.get("estimated_capacity_mw")
            for record in records
            if record.get("estimated_capacity_mw") is not None
        ),
        default=installed_capacity,
    )

    source_links = []
    source_ids = defaultdict(lambda: None)
    for record in records:
        source_ids[record["source"]] = record["source_id"]
        source_links.append(
            {
                "source_type": record["source"],
                "source_id": record["source_id"],
                "source_url": record.get("source_url"),
                "document_url": record.get("document_url"),
                "last_seen_date": record.get("record_updated_at"),
                "raw_table": f"raw_{record['source']}",
                "raw_payload": record.get("raw_payload", {}),
                "is_mock": bool(record.get("is_mock")),
            }
        )

    merged = {
        "id": _unique_slug(records, slug_counter),
        "canonical_name": best.get("project_name"),
        "alternative_names": alternative_names,
        "company_name": _pick_best_value(records, "company_name"),
        "company_registry_code": _pick_best_value(records, "company_registry_code"),
        "status": _pick_status(records),
        "installed_capacity_mw": installed_capacity,
        "estimated_capacity_mw": estimated_capacity,
        "county": _pick_best_value(records, "county"),
        "municipality": _pick_best_value(records, "municipality"),
        "settlement": _pick_best_value(records, "settlement"),
        "address": _pick_best_value(records, "address"),
        "cadastral_unit": _pick_best_value(records, "cadastral_unit"),
        "latitude": latitude,
        "longitude": longitude,
        "geometry": f"POINT ({longitude} {latitude})" if latitude is not None and longitude is not None else None,
        "source_elering_id": source_ids["elering"],
        "source_kotkas_id": source_ids["kotkas"],
        "source_ehr_id": source_ids["ehr"],
        "source_links": source_links,
        "first_seen_date": first_seen_date,
        "last_updated_date": last_updated_date,
        "confidence_score": 0,
        "notes": (
            "Mock dataset. Replace with approved official or manual public-source imports for production use."
            if any(record.get("is_mock") for record in records)
            else None
        ),
    }
    merged["confidence_score"] = compute_confidence(merged)
    return merged


def deduplicate_frame(frame: pd.DataFrame) -> pd.DataFrame:
    records = frame.to_dict(orient="records")
    if not records:
        return pd.DataFrame()

    union_find = UnionFind.create(len(records))
    for left_index in range(len(records)):
        for right_index in range(left_index + 1, len(records)):
            if should_merge(records[left_index], records[right_index]):
                union_find.union(left_index, right_index)

    clusters: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for index, record in enumerate(records):
        clusters[union_find.find(index)].append(record)

    slug_counter: dict[str, int] = defaultdict(int)
    merged_records = [merge_record_cluster(cluster, slug_counter) for cluster in clusters.values()]
    result = pd.DataFrame(merged_records)
    if not result.empty:
        result["source_links"] = result["source_links"].apply(lambda items: items)
        result["alternative_names"] = result["alternative_names"].apply(lambda items: items)
    return result.sort_values(["county", "canonical_name"], na_position="last").reset_index(drop=True)
