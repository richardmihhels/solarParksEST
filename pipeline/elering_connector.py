from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

from pipeline.config import (
    ELERING_CONNECTIONS_URL,
    ELERING_OFFICIAL_CACHE_PATH,
    MANUAL_DATA_DIR,
    MANUAL_SOURCE_DIRS,
    MOCK_DATA_DIR,
    get_connector_mode,
    get_public_source_timeout_seconds,
)


RAW_COLUMNS = [
    "source_id",
    "project_name",
    "company_name",
    "company_registry_code",
    "installed_capacity_mw",
    "connection_point",
    "status",
    "commissioning_date",
    "county",
    "municipality",
    "settlement",
    "address",
    "cadastral_unit",
    "latitude",
    "longitude",
    "source_url",
]

OUTPUT_COLUMNS = [
    "source_id",
    "project_name",
    "company_name",
    "company_registry_code",
    "installed_capacity_mw",
    "estimated_capacity_mw",
    "connection_point",
    "status",
    "status_raw",
    "phase_raw",
    "commissioning_date",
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
    "source",
    "access_mode",
    "is_mock",
    "extracted_at",
    "raw_payload",
]

SOLAR_TERMS = ("paike", "paikese", "solar", "fotovol", "photovolta")
WORKBOOK_TERMS = (
    "liitumistaotlus",
    "liitumispakkumus",
    "liitumisleping",
    "tootmismoodul",
)
HEADER_TERMS = (
    "arinimi",
    "registri",
    "tootmismoodul",
    "elektrijaam",
    "energiaallikas",
    "voimsus",
    "liitumispunkt",
    "asukoht",
)


def _fold(value: Any) -> str:
    text = "" if value is None or pd.isna(value) else str(value)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = text.casefold()
    return re.sub(r"\s+", " ", text).strip()


def _text(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    return text or None


def _parse_power_mw(value: Any, header: str | None = None) -> float | None:
    text = _text(value)
    if not text:
        return None
    folded_header = _fold(header)
    folded_value = _fold(text)
    number_match = re.search(r"[-+]?\d+(?:[,.]\d+)?", folded_value)
    if not number_match:
        return None
    number = float(number_match.group(0).replace(",", "."))
    if "kw" in folded_header or re.search(r"\bkwp?\b", folded_value):
        number = number / 1000
    return round(number, 3)


def _parse_date_from_text(value: Any) -> str | None:
    text = _text(value)
    if not text:
        return None
    match = re.search(r"\b(20\d{2})[._-](\d{1,2})[._-](\d{1,2})\b", text)
    if match:
        year, month, day = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"
    match = re.search(r"\b(\d{1,2})[._-](\d{1,2})[._-](20\d{2})\b", text)
    if match:
        day, month, year = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"
    return None


def _has_solar_text(value: str) -> bool:
    return any(term in value for term in SOLAR_TERMS) or bool(re.search(r"\bpv\b", value))


def _select_column(columns: list[str], *patterns: str) -> str | None:
    for column in columns:
        folded = _fold(column)
        if any(re.search(pattern, folded) for pattern in patterns):
            return column
    return None


def _status_from_source(source_label: str, row_status: Any = None) -> str:
    combined = f"{_fold(source_label)} {_fold(row_status)}"
    if "uhendatud" in combined or "tootmismoodul" in combined and "andmed_202" in combined:
        return "active"
    if "solmitud" in combined or "taitmisel" in combined:
        return "under_construction"
    if "pakkumus" in combined or "kooskolast" in combined:
        return "permitted"
    if "taotlus" in combined or "menetlus" in combined:
        return "planned"
    return _text(row_status) or "planned"


def _make_source_id(source_url: str, sheet_name: str, row_index: Any, row: dict[str, Any]) -> str:
    parts = [
        source_url,
        sheet_name,
        str(row_index),
        str(row.get("project_name") or ""),
        str(row.get("company_name") or ""),
        str(row.get("installed_capacity_mw") or ""),
    ]
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:14]
    return f"ELERING-{digest}"


def _infer_header_row(raw: pd.DataFrame) -> int | None:
    best_index: int | None = None
    best_score = 0
    for index, row in raw.head(40).iterrows():
        values = [_fold(value) for value in row.tolist()]
        score = sum(1 for value in values if any(term in value for term in HEADER_TERMS))
        non_empty = sum(1 for value in values if value)
        if score > best_score and non_empty >= 3:
            best_score = score
            best_index = int(index)
    if best_score >= 2:
        return best_index
    return None


def _table_from_raw_sheet(raw: pd.DataFrame) -> pd.DataFrame:
    header_index = _infer_header_row(raw)
    if header_index is None:
        return pd.DataFrame()
    header_values = []
    seen: dict[str, int] = {}
    for offset, value in enumerate(raw.iloc[header_index].tolist()):
        header = _text(value) or f"column_{offset}"
        header = re.sub(r"\s+", " ", header.replace("\n", " ")).strip()
        seen[header] = seen.get(header, 0) + 1
        if seen[header] > 1:
            header = f"{header}_{seen[header]}"
        header_values.append(header)
    table = raw.iloc[header_index + 1 :].copy()
    table.columns = header_values
    table = table.dropna(how="all")
    return table


def _records_from_table(
    table: pd.DataFrame,
    *,
    source_url: str,
    source_label: str,
    sheet_name: str,
    extracted_at: str,
    is_mock: bool,
    access_mode: str,
) -> list[dict[str, Any]]:
    if table.empty:
        return []
    columns = list(table.columns)
    company_column = _select_column(columns, r"arinimi", r"ettevot", r"taotleja", r"turuosaline", r"omanik")
    registry_column = _select_column(columns, r"registr", r"reg\.?\s*kood")
    name_column = _select_column(columns, r"tootmismooduli.*nimi", r"elektrijaama.*nimi", r"jaama.*nimi", r"\bnimi\b")
    source_column = _select_column(columns, r"energiaallikas", r"elektrijaama.*tuup", r"\btuup\b", r"\btype\b", r"liik", r"tehnoloogia", r"kutu")
    capacity_column = _select_column(columns, r"liitumisvoims", r"netovoims", r"aktiivvoims", r"voims")
    connection_column = _select_column(columns, r"liitumispunkt", r"alajaam", r"connection")
    status_column = _select_column(columns, r"staatus", r"olek", r"etapp")
    address_column = _select_column(columns, r"aadress", r"asukoht", r"location")
    county_column = _select_column(columns, r"maakond")
    municipality_column = _select_column(columns, r"vald", r"linn", r"omavalitsus", r"kov")
    settlement_column = _select_column(columns, r"asula", r"kyla", r"kula", r"alevik")
    cadastral_column = _select_column(columns, r"katastr")
    commissioning_column = _select_column(columns, r"pingest", r"kasutus", r"uhend", r"kuupaev", r"date")

    record_updated_at = _parse_date_from_text(source_label) or _parse_date_from_text(source_url) or extracted_at[:10]
    records: list[dict[str, Any]] = []
    for row_index, row in table.iterrows():
        raw_payload = {str(column): (_text(row.get(column)) or None) for column in columns}
        combined_text = " ".join(_fold(value) for value in raw_payload.values() if value)
        source_text = _fold(row.get(source_column)) if source_column else ""
        name_text = _fold(row.get(name_column)) if name_column else ""
        solar_scope = f"{source_text} {name_text}" if source_column or name_column else combined_text
        if not _has_solar_text(solar_scope):
            continue

        capacity = _parse_power_mw(row.get(capacity_column), capacity_column) if capacity_column else None
        if capacity is None or capacity < 1:
            continue
        company = _text(row.get(company_column)) if company_column else None
        project_name = _text(row.get(name_column)) if name_column else None
        address = _text(row.get(address_column)) if address_column else None
        if not project_name:
            location = address or (_text(row.get(connection_column)) if connection_column else None)
            if company and location:
                project_name = f"{company} päikesepark {location}"
            elif location:
                project_name = f"Päikesepark {location}"
            elif company:
                project_name = f"{company} päikesepark"
            else:
                project_name = "Päikesepark"

        commissioning_date = _parse_date_from_text(row.get(commissioning_column)) if commissioning_column else None
        record = {
            "source_id": _make_source_id(
                source_url,
                sheet_name,
                row_index,
                {
                    "project_name": project_name,
                    "company_name": company,
                    "installed_capacity_mw": capacity,
                },
            ),
            "project_name": project_name,
            "company_name": company,
            "company_registry_code": _text(row.get(registry_column)) if registry_column else None,
            "installed_capacity_mw": capacity,
            "estimated_capacity_mw": capacity,
            "connection_point": _text(row.get(connection_column)) if connection_column else None,
            "status": _status_from_source(source_label, row.get(status_column) if status_column else None),
            "status_raw": _text(row.get(status_column)) if status_column else _status_from_source(source_label),
            "phase_raw": source_label,
            "commissioning_date": commissioning_date,
            "county": _text(row.get(county_column)) if county_column else None,
            "municipality": _text(row.get(municipality_column)) if municipality_column else None,
            "settlement": _text(row.get(settlement_column)) if settlement_column else None,
            "address": address,
            "cadastral_unit": _text(row.get(cadastral_column)) if cadastral_column else None,
            "latitude": None,
            "longitude": None,
            "source_url": source_url,
            "document_url": source_url,
            "record_updated_at": record_updated_at,
            "source": "elering",
            "access_mode": access_mode,
            "is_mock": is_mock,
            "extracted_at": extracted_at,
            "raw_payload": {
                "source_label": source_label,
                "sheet_name": sheet_name,
                "row_index": int(row_index) if isinstance(row_index, int) else str(row_index),
                "row": raw_payload,
            },
        }
        records.append(record)
    return records


def _records_from_workbook(
    content: bytes,
    *,
    source_url: str,
    source_label: str,
    extracted_at: str,
    is_mock: bool,
    access_mode: str,
) -> list[dict[str, Any]]:
    workbook = pd.read_excel(BytesIO(content), sheet_name=None, header=None, dtype=object)
    records: list[dict[str, Any]] = []
    for sheet_name, raw in workbook.items():
        table = _table_from_raw_sheet(raw)
        records.extend(
            _records_from_table(
                table,
                source_url=source_url,
                source_label=source_label,
                sheet_name=str(sheet_name),
                extracted_at=extracted_at,
                is_mock=is_mock,
                access_mode=access_mode,
            )
        )
    return records


def _empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=OUTPUT_COLUMNS)


def _finalize_frame(frame: pd.DataFrame, *, access_mode: str, is_mock: bool, extracted_at: str) -> pd.DataFrame:
    if frame.empty:
        return _empty_frame()
    frame = frame.rename(columns={"name": "project_name", "owner_operator": "company_name"})
    for column in RAW_COLUMNS:
        if column not in frame:
            frame[column] = None
    if "estimated_capacity_mw" not in frame:
        frame["estimated_capacity_mw"] = frame["installed_capacity_mw"]
    frame["source"] = "elering"
    frame["status_raw"] = frame.get("status")
    frame["phase_raw"] = frame.get("status")
    frame["document_url"] = frame.get("document_url", None)
    frame["record_updated_at"] = frame.get("commissioning_date")
    frame["access_mode"] = access_mode
    frame["is_mock"] = is_mock
    frame["extracted_at"] = extracted_at
    if "raw_payload" not in frame:
        frame["raw_payload"] = frame.reindex(columns=RAW_COLUMNS).apply(lambda row: row.to_dict(), axis=1)
    else:
        frame["raw_payload"] = frame["raw_payload"].apply(parse_raw_payload)
    return frame.reindex(columns=OUTPUT_COLUMNS)


def parse_raw_payload(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    text = _text(value)
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"raw": text}


class EleringConnector:
    source_name = "elering"

    def __init__(self, mode: str | None = None) -> None:
        self.mode = (mode or get_connector_mode(self.source_name)).lower()

    def fetch(self) -> pd.DataFrame:
        if self.mode == "mock":
            return self._load_mock()
        if self.mode == "manual":
            return self._load_manual()
        if self.mode == "official":
            return self._load_official()
        raise ValueError(f"Unsupported Elering mode: {self.mode}")

    def _load_mock(self) -> pd.DataFrame:
        return self._load_csv(MOCK_DATA_DIR / "elering_modules.csv", is_mock=True)

    def _load_manual(self) -> pd.DataFrame:
        manual_csv = MANUAL_DATA_DIR / "elering_manual.csv"
        if manual_csv.exists():
            return self._load_csv(manual_csv, is_mock=False)

        manual_dir = MANUAL_SOURCE_DIRS["elering"]
        extracted_at = datetime.now(timezone.utc).isoformat()
        records: list[dict[str, Any]] = []
        for path in sorted(manual_dir.glob("*.csv")):
            frame = pd.read_csv(path)
            records.extend(
                _finalize_frame(frame, access_mode=self.mode, is_mock=False, extracted_at=extracted_at).to_dict(
                    orient="records"
                )
            )
        for path in sorted(manual_dir.glob("*.xlsx")):
            records.extend(
                _records_from_workbook(
                    path.read_bytes(),
                    source_url=str(path),
                    source_label=path.name,
                    extracted_at=extracted_at,
                    is_mock=False,
                    access_mode=self.mode,
                )
            )
        if not records:
            raise FileNotFoundError(
                f"Elering manual input not found. Put elering_manual.csv in {MANUAL_DATA_DIR} "
                f"or CSV/XLSX files in {manual_dir}, or use ELERING_SOURCE_MODE=mock."
            )
        return pd.DataFrame(records).reindex(columns=OUTPUT_COLUMNS)

    def _load_official(self) -> pd.DataFrame:
        try:
            frame = self._fetch_official()
        except requests.RequestException:
            frame = self._load_cache()
        if not frame.empty:
            self._write_cache(frame)
            return frame
        return self._load_cache()

    def _fetch_official(self) -> pd.DataFrame:
        extracted_at = datetime.now(timezone.utc).isoformat()
        timeout = get_public_source_timeout_seconds()
        response = requests.get(ELERING_CONNECTIONS_URL, timeout=timeout)
        response.raise_for_status()
        workbooks = self._discover_workbook_links(response.text)
        records: list[dict[str, Any]] = []
        for label, url in workbooks:
            file_response = requests.get(url, timeout=timeout)
            file_response.raise_for_status()
            records.extend(
                _records_from_workbook(
                    file_response.content,
                    source_url=url,
                    source_label=label,
                    extracted_at=extracted_at,
                    is_mock=False,
                    access_mode=self.mode,
                )
            )
        if not records:
            return _empty_frame()
        return pd.DataFrame(records).reindex(columns=OUTPUT_COLUMNS)

    def _discover_workbook_links(self, html: str) -> list[tuple[str, str]]:
        soup = BeautifulSoup(html, "html.parser")
        links: list[tuple[str, str]] = []
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"])
            label = anchor.get_text(" ", strip=True) or href
            combined = _fold(f"{label} {href}")
            if not re.search(r"\.xlsx?(?:$|\?)", href, flags=re.IGNORECASE):
                continue
            if not any(term in combined for term in WORKBOOK_TERMS):
                continue
            links.append((label, urljoin(ELERING_CONNECTIONS_URL, href)))
        return links

    def _load_csv(self, path: Path, *, is_mock: bool) -> pd.DataFrame:
        if not path.exists():
            raise FileNotFoundError(
                f"Elering input file not found: {path}. "
                "Create the manual import file or use SOURCE_UPDATE_MODE=mock."
            )
        extracted_at = datetime.now(timezone.utc).isoformat()
        frame = pd.read_csv(path)
        return _finalize_frame(frame, access_mode=self.mode, is_mock=is_mock, extracted_at=extracted_at)

    def _load_cache(self) -> pd.DataFrame:
        if not ELERING_OFFICIAL_CACHE_PATH.exists():
            return _empty_frame()
        frame = pd.read_csv(ELERING_OFFICIAL_CACHE_PATH)
        for column in OUTPUT_COLUMNS:
            if column not in frame:
                frame[column] = None
        frame["raw_payload"] = frame["raw_payload"].apply(parse_raw_payload)
        return frame.reindex(columns=OUTPUT_COLUMNS)

    def _write_cache(self, frame: pd.DataFrame) -> None:
        cache_frame = frame.copy()
        cache_frame["raw_payload"] = cache_frame["raw_payload"].apply(lambda value: json.dumps(value, ensure_ascii=False))
        ELERING_OFFICIAL_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        cache_frame.to_csv(ELERING_OFFICIAL_CACHE_PATH, index=False)


def fetch_elering(mode: str | None = None) -> pd.DataFrame:
    return EleringConnector(mode=mode).fetch()
