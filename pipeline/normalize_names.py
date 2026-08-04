from __future__ import annotations

import re
import unicodedata
from typing import Any

import pandas as pd


COMPANY_SUFFIX_REPLACEMENTS = {
    r"\bou\b": "OÜ",
    r"\bas\b": "AS",
}

SOLAR_REPLACEMENTS = {
    r"\bpv\b": "solar",
    r"\bpaikesepark\b": "solar park",
    r"\bpäikesepark\b": "solar park",
    r"\bpäikesejaam\b": "solar plant",
    r"\bsolar hub\b": "solar hub",
    r"\barray\b": "array",
}


def normalize_whitespace(value: str | None) -> str | None:
    if value is None or pd.isna(value):
        return None
    value = re.sub(r"\s+", " ", str(value)).strip()
    return value or None


def title_preserving_acronyms(value: str) -> str:
    def normalize_token(token: str) -> str:
        if "-" in token:
            return "-".join(normalize_token(part) for part in token.split("-"))
        if token.upper() in {"AS", "OÜ", "PV"}:
            return token.upper().replace("PV", "Solar")
        if token.isupper() and len(token) > 1:
            return token
        return token.capitalize()

    tokens = []
    for token in value.split():
        tokens.append(normalize_token(token))
    return " ".join(tokens)


def normalize_company_name(name: str | None) -> str | None:
    name = normalize_whitespace(name)
    if not name:
        return None
    lowered = name.casefold()
    for pattern, replacement in COMPANY_SUFFIX_REPLACEMENTS.items():
        lowered = re.sub(pattern, replacement, lowered, flags=re.IGNORECASE)
    normalized = title_preserving_acronyms(lowered)
    normalized = normalized.replace("Ou", "OÜ")
    return normalized


def normalize_park_name(name: str | None) -> str | None:
    name = normalize_whitespace(name)
    if not name:
        return None
    lowered = name.casefold()
    for pattern, replacement in SOLAR_REPLACEMENTS.items():
        lowered = re.sub(pattern, replacement, lowered, flags=re.IGNORECASE)
    lowered = lowered.replace("sample laane", "sample lääne")
    normalized = title_preserving_acronyms(lowered)
    return normalized


def ascii_key(value: str | None) -> str | None:
    value = normalize_whitespace(value)
    if not value:
        return None
    folded = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    folded = folded.casefold()
    folded = re.sub(r"[^a-z0-9]+", " ", folded)
    return re.sub(r"\s+", " ", folded).strip()


def build_match_key(value: str | None) -> str | None:
    value = ascii_key(value)
    if not value:
        return None
    for pattern, replacement in SOLAR_REPLACEMENTS.items():
        value = re.sub(pattern, replacement, value, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", value).strip()


def parse_capacity_mw(value: Any) -> float | None:
    if value is None or value == "" or pd.isna(value):
        return None
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def normalize_status(source: str, status_raw: str | None, phase_raw: str | None = None) -> str:
    combined = " ".join(filter(None, [status_raw, phase_raw])).casefold()
    if source == "elering" and "active" in combined:
        return "active"
    if "ehitis_seisund_olema" in combined or "olemas" in combined or "kasutusel" in combined:
        return "active"
    if "ehitis_seisund_pysti" in combined or "ehitamisel" in combined or "püstitamisel" in combined:
        return "under_construction"
    if "ehitis_seisund_kavan" in combined or "kavandatav" in combined:
        return "planned"
    if "ehitam_luba" in combined or "ehitusluba antud" in combined or "kasut_luba" in combined:
        return "permitted"
    if "in_use" in combined or "active" in combined:
        return "active"
    if "under_construction" in combined or "construction_permit" in combined or "construction" in combined:
        return "under_construction"
    if "permit granted" in combined or "permit_issued" in combined or "building_permit" in combined or "permitted" in combined:
        return "permitted"
    if "planned" in combined or "submitted" in combined or "review ongoing" in combined or "proceeding" in combined:
        return "planned"
    return "unknown"


def normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    project_name = normalize_park_name(record.get("project_name"))
    company_name = normalize_company_name(record.get("company_name"))
    address = normalize_whitespace(record.get("address"))
    municipality = normalize_whitespace(record.get("municipality"))
    county = normalize_whitespace(record.get("county"))
    settlement = normalize_whitespace(record.get("settlement"))
    cadastral_unit = normalize_whitespace(record.get("cadastral_unit"))

    installed_capacity_mw = parse_capacity_mw(record.get("installed_capacity_mw"))
    estimated_capacity_mw = parse_capacity_mw(record.get("estimated_capacity_mw")) or installed_capacity_mw

    return {
        **record,
        "raw_name": normalize_whitespace(record.get("project_name")),
        "project_name": project_name,
        "company_name": company_name,
        "company_registry_code": normalize_whitespace(record.get("company_registry_code")),
        "status": normalize_status(
            str(record.get("source")),
            normalize_whitespace(record.get("status_raw")),
            normalize_whitespace(record.get("phase_raw")),
        ),
        "installed_capacity_mw": installed_capacity_mw,
        "estimated_capacity_mw": estimated_capacity_mw,
        "county": county,
        "municipality": municipality,
        "settlement": settlement,
        "address": address,
        "address_key": ascii_key(address),
        "cadastral_unit": cadastral_unit,
        "name_key": build_match_key(project_name),
        "company_key": build_match_key(company_name),
        "latitude": parse_capacity_mw(record.get("latitude")),
        "longitude": parse_capacity_mw(record.get("longitude")),
    }


def normalize_frame(frame: pd.DataFrame, source_name: str) -> pd.DataFrame:
    records = [normalize_record(record) for record in frame.to_dict(orient="records")]
    normalized = pd.DataFrame(records)
    normalized["source"] = source_name
    return normalized
