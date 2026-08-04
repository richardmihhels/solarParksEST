from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from pipeline.confidence import compute_confidence
from pipeline.normalize_names import build_match_key, normalize_park_name, parse_capacity_mw


def _valid_text(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def _capacity(value: Any) -> float | None:
    return parse_capacity_mw(value)


def _append_source_link(park: pd.Series, source: dict[str, Any]) -> list[dict[str, Any]]:
    source_links = park.get("source_links") or []
    source_links = list(source_links) if isinstance(source_links, list) else []
    source_links.append(source)
    return source_links


def _source_link(row: pd.Series) -> dict[str, Any]:
    today = date.today().isoformat()
    return {
        "source_type": "public_major_park",
        "source_id": _valid_text(row.get("park_name")),
        "source_url": _valid_text(row.get("source_url")),
        "document_url": None,
        "last_seen_date": today,
        "raw_table": "public_major_parks",
        "raw_payload": {
            "park_name": _valid_text(row.get("park_name")),
            "company_name": _valid_text(row.get("company_name")),
            "status": _valid_text(row.get("status")),
            "installed_capacity_mw": _capacity(row.get("installed_capacity_mw")),
            "estimated_capacity_mw": _capacity(row.get("estimated_capacity_mw")),
            "source_name": _valid_text(row.get("source_name")),
            "notes": _valid_text(row.get("notes")),
        },
        "is_mock": False,
    }


def _match_row(master: pd.DataFrame, row: pd.Series) -> int | None:
    name_key = build_match_key(row.get("park_name"))
    address_match = _valid_text(row.get("address_match"))
    municipality = _valid_text(row.get("municipality"))
    county = _valid_text(row.get("county"))

    candidates = master.copy()
    if county and "county" in candidates:
        candidates = candidates[candidates["county"].eq(county)]
    if municipality and "municipality" in candidates:
        candidates = candidates[candidates["municipality"].eq(municipality)]

    if address_match:
        address_key = address_match.casefold()
        address_hits = candidates[
            candidates["address"].fillna("").str.casefold().str.contains(address_key, regex=False)
            | candidates["canonical_name"].fillna("").str.casefold().str.contains(address_key, regex=False)
        ]
        if len(address_hits) == 1:
            return int(address_hits.index[0])
        if len(address_hits) > 1:
            exact_address = address_hits[
                address_hits["address"].fillna("").str.casefold().str.endswith(f", {address_key}")
            ]
            if len(exact_address) == 1:
                return int(exact_address.index[0])

    if name_key:
        name_hits = candidates[
            candidates["canonical_name"].fillna("").map(build_match_key).eq(name_key)
        ]
        if len(name_hits) == 1:
            return int(name_hits.index[0])

    return None


def _unique_slug(base_slug: str, existing_ids: set[str]) -> str:
    if base_slug not in existing_ids:
        return base_slug
    counter = 2
    while f"{base_slug}-{counter}" in existing_ids:
        counter += 1
    return f"{base_slug}-{counter}"


def _new_master_record(row: pd.Series, existing_ids: set[str]) -> dict[str, Any]:
    name = normalize_park_name(row.get("park_name")) or str(row.get("park_name"))
    municipality = _valid_text(row.get("municipality")) or "estonia"
    slug_source = f"{name}-{municipality}".casefold()
    slug = "".join(ch if ch.isalnum() else "-" for ch in slug_source)
    slug = "-".join(part for part in slug.split("-") if part)
    slug = _unique_slug(slug, existing_ids)
    existing_ids.add(slug)
    installed_capacity = _capacity(row.get("installed_capacity_mw"))
    estimated_capacity = _capacity(row.get("estimated_capacity_mw")) or installed_capacity
    today = date.today().isoformat()
    record = {
        "id": slug,
        "canonical_name": name,
        "alternative_names": [],
        "company_name": _valid_text(row.get("company_name")),
        "company_registry_code": _valid_text(row.get("company_registry_code")),
        "status": _valid_text(row.get("status")) or "unknown",
        "installed_capacity_mw": installed_capacity,
        "estimated_capacity_mw": estimated_capacity,
        "county": _valid_text(row.get("county")),
        "municipality": _valid_text(row.get("municipality")),
        "settlement": None,
        "address": _valid_text(row.get("address_match")),
        "cadastral_unit": None,
        "latitude": None,
        "longitude": None,
        "geometry": None,
        "source_elering_id": None,
        "source_kotkas_id": None,
        "source_ehr_id": None,
        "source_links": [_source_link(row)],
        "first_seen_date": today,
        "last_updated_date": today,
        "confidence_score": 0,
        "notes": _valid_text(row.get("notes")),
    }
    record["confidence_score"] = compute_confidence(record)
    return record


def apply_public_major_parks(master_frame: pd.DataFrame, path: Path) -> pd.DataFrame:
    if not path.exists():
        return master_frame
    public_rows = pd.read_csv(path)
    if public_rows.empty:
        return master_frame

    enriched = master_frame.copy()
    new_records: list[dict[str, Any]] = []
    existing_ids = set(str(value) for value in enriched["id"].dropna())
    for _, row in public_rows.iterrows():
        index = _match_row(enriched, row)
        if index is None:
            new_records.append(_new_master_record(row, existing_ids))
            continue

        installed_capacity = _capacity(row.get("installed_capacity_mw"))
        estimated_capacity = _capacity(row.get("estimated_capacity_mw")) or installed_capacity
        if installed_capacity is not None:
            current = _capacity(enriched.at[index, "installed_capacity_mw"])
            if current is None or installed_capacity > current:
                enriched.at[index, "installed_capacity_mw"] = installed_capacity
        if estimated_capacity is not None:
            current = _capacity(enriched.at[index, "estimated_capacity_mw"])
            if current is None or estimated_capacity > current:
                enriched.at[index, "estimated_capacity_mw"] = estimated_capacity
        if not _valid_text(enriched.at[index, "company_name"]):
            enriched.at[index, "company_name"] = _valid_text(row.get("company_name"))
        if not _valid_text(enriched.at[index, "company_registry_code"]):
            enriched.at[index, "company_registry_code"] = _valid_text(row.get("company_registry_code"))
        enriched.at[index, "source_links"] = _append_source_link(enriched.loc[index], _source_link(row))
        enriched.at[index, "confidence_score"] = compute_confidence(enriched.loc[index].to_dict())

    if new_records:
        new_frame = pd.DataFrame(new_records).reindex(columns=enriched.columns)
        non_empty_columns = [column for column in new_frame.columns if not new_frame[column].isna().all()]
        enriched = pd.concat([enriched, new_frame[non_empty_columns]], ignore_index=True)
        enriched = enriched.reindex(columns=master_frame.columns)
    return enriched.sort_values(["county", "canonical_name"], na_position="last").reset_index(drop=True)
