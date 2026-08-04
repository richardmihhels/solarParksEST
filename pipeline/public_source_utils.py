from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd

from pipeline.source_record_enrichment import STANDARD_SOURCE_COLUMNS, empty_source_frame, parse_source_payload, valid_text


SOLAR_KEYWORDS = ("paike", "paikese", "solar", "fotovol", "photovolta")
CADASTRAL_RE = re.compile(r"\b\d{5}:\d{3}:\d{4}\b")
REGISTRY_CODE_RE = re.compile(r"\b\d{8}\b")
COMPANY_RE = re.compile(
    r"\b([A-ZÕÄÖÜ0-9][A-Za-zÕÄÖÜõäöü0-9&.,' -]{1,90}\s(?:OÜ|AS|UÜ|TÜ|MTÜ))\b"
)


def fold_text(value: Any) -> str:
    text = valid_text(value) or ""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.casefold()
    return re.sub(r"\s+", " ", text).strip()


def has_solar_keyword(value: Any) -> bool:
    folded = fold_text(value)
    return any(keyword in folded for keyword in SOLAR_KEYWORDS) or bool(re.search(r"\bpv\b", folded))


def parse_power_mw(value: Any, *, require_unit: bool = False) -> float | None:
    text = valid_text(value)
    if not text:
        return None
    folded = fold_text(text).replace("mwp", "mw").replace("kwp", "kw")
    matches = re.findall(r"(\d+(?:[,.]\d+)?)\s*(mw|kw)?", folded)
    if not matches:
        return None
    values: list[float] = []
    unit_values: list[float] = []
    for number_text, unit in matches:
        number = float(number_text.replace(",", "."))
        if unit == "kw":
            number = number / 1000
        values.append(number)
        if unit:
            unit_values.append(number)
    if require_unit and not unit_values:
        return None
    values = unit_values or values
    if not values:
        return None
    return round(max(values), 3)


def stable_source_id(prefix: str, *parts: Any) -> str:
    digest = hashlib.sha1("|".join(str(part or "") for part in parts).encode("utf-8")).hexdigest()[:14]
    return f"{prefix}-{digest}"


def extract_company(text: Any) -> str | None:
    value = valid_text(text)
    if not value:
        return None
    match = COMPANY_RE.search(value)
    if not match:
        return None
    candidate = match.group(1).strip(" ,.;")
    candidate = re.split(r"[.;]\s*", candidate)[-1].strip(" ,.;")
    return candidate or None


def extract_registry_code(text: Any) -> str | None:
    match = REGISTRY_CODE_RE.search(valid_text(text) or "")
    return match.group(0) if match else None


def extract_cadastral_unit(text: Any) -> str | None:
    matches = CADASTRAL_RE.findall(valid_text(text) or "")
    return "; ".join(dict.fromkeys(matches)) if matches else None


def source_frame_from_records(records: list[dict[str, Any]]) -> pd.DataFrame:
    if not records:
        return empty_source_frame()
    return pd.DataFrame(records).reindex(columns=STANDARD_SOURCE_COLUMNS)


def read_source_cache(path: Path) -> pd.DataFrame:
    if not path.exists():
        return empty_source_frame()
    frame = pd.read_csv(path)
    for column in STANDARD_SOURCE_COLUMNS:
        if column not in frame:
            frame[column] = None
    frame["raw_payload"] = frame["raw_payload"].apply(parse_source_payload)
    return frame.reindex(columns=STANDARD_SOURCE_COLUMNS)


def write_source_cache(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    export = frame.reindex(columns=STANDARD_SOURCE_COLUMNS).copy()
    export["raw_payload"] = export["raw_payload"].apply(lambda value: json.dumps(value, ensure_ascii=False))
    export.to_csv(path, index=False)
