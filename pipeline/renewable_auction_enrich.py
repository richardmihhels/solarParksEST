from __future__ import annotations

import re
from datetime import date
from io import BytesIO
from typing import Any
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover - optional until requirements are installed locally.
    PdfReader = None

from pipeline.config import (
    ELERING_RESULTS_URL,
    RENEWABLE_AUCTION_CACHE_PATH,
    RENEWABLE_AUCTION_URLS_PATH,
    get_live_public_source_fetch_enabled,
    get_public_source_timeout_seconds,
)
from pipeline.public_source_utils import (
    extract_cadastral_unit,
    extract_company,
    extract_registry_code,
    fold_text,
    has_solar_keyword,
    parse_power_mw,
    read_source_cache,
    source_frame_from_records,
    stable_source_id,
    valid_text,
    write_source_cache,
)


TABLE_COLUMN_PATTERNS = {
    "company_name": (r"pakkuja", r"tootja", r"arinimi", r"ettevot", r"omanik", r"taotleja"),
    "company_registry_code": (r"registr", r"reg\.?\s*kood"),
    "project_name": (r"projekt", r"tootmisseade", r"elektrijaam", r"nimi"),
    "capacity": (r"voims", r"mw", r"kw", r"kogus"),
    "county": (r"maakond",),
    "municipality": (r"vald", r"linn", r"kov", r"omavalitsus"),
    "address": (r"asukoht", r"aadress", r"location"),
    "cadastral_unit": (r"katastr",),
    "status": (r"staatus", r"otsus", r"tulemus"),
}
DEFAULT_RESULT_URLS = [
    "https://www.riigiteataja.ee/akt/330012024001",
    "https://www.riigiteataja.ee/akt/313082022001",
]


def _select_column(columns: list[str], patterns: tuple[str, ...]) -> str | None:
    for column in columns:
        folded = fold_text(column)
        if any(re.search(pattern, folded) for pattern in patterns):
            return column
    return None


def _row_text(row: pd.Series) -> str:
    return " ".join(valid_text(value) or "" for value in row.tolist())


def _project_name(row_text: str, company_name: str | None, address: str | None) -> str:
    match = re.search(r"([A-ZÕÄÖÜa-zõäöü0-9 .'-]{2,80}päikese(?:park|elektrijaam)[^,.;\n]*)", row_text)
    if match:
        return re.sub(r"\s+", " ", match.group(1)).strip(" ,.;")
    if address:
        return f"Päikesepark {address}"
    if company_name:
        return f"{company_name} päikesepark"
    return "Päikesepark"


def parse_auction_table(table: pd.DataFrame, source_url: str, source_label: str | None = None) -> pd.DataFrame:
    if table.empty:
        return source_frame_from_records([])
    table = table.rename(columns={column: str(column).replace("\n", " ").strip() for column in table.columns})
    columns = list(table.columns)
    selected = {name: _select_column(columns, patterns) for name, patterns in TABLE_COLUMN_PATTERNS.items()}
    records: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for row_index, row in table.iterrows():
        combined = _row_text(row)
        if not has_solar_keyword(combined):
            continue
        capacity_source = row.get(selected["capacity"]) if selected["capacity"] else combined
        capacity = parse_power_mw(capacity_source)
        company_name = valid_text(row.get(selected["company_name"])) if selected["company_name"] else extract_company(combined)
        registry_code = (
            valid_text(row.get(selected["company_registry_code"]))
            if selected["company_registry_code"]
            else extract_registry_code(combined)
        )
        address = valid_text(row.get(selected["address"])) if selected["address"] else None
        project_name = valid_text(row.get(selected["project_name"])) if selected["project_name"] else None
        if not project_name:
            project_name = _project_name(combined, company_name, address)
        record = {
            "source_type": "renewable_auction",
            "source_id": stable_source_id("AUCTION", source_url, row_index, company_name, registry_code, capacity),
            "project_name": project_name,
            "company_name": company_name,
            "company_registry_code": registry_code,
            "status": "planned",
            "installed_capacity_mw": None,
            "estimated_capacity_mw": capacity,
            "county": valid_text(row.get(selected["county"])) if selected["county"] else None,
            "municipality": valid_text(row.get(selected["municipality"])) if selected["municipality"] else None,
            "settlement": None,
            "address": address,
            "cadastral_unit": (
                valid_text(row.get(selected["cadastral_unit"]))
                if selected["cadastral_unit"]
                else extract_cadastral_unit(combined)
            ),
            "latitude": None,
            "longitude": None,
            "source_url": source_url,
            "document_url": source_url,
            "record_updated_at": today,
            "notes": valid_text(source_label),
            "raw_payload": {
                "source_label": source_label,
                "row_index": int(row_index) if isinstance(row_index, int) else str(row_index),
                "row": {str(column): valid_text(row.get(column)) for column in columns},
            },
        }
        records.append(record)
    return source_frame_from_records(records)


def parse_auction_pdf_bytes(content: bytes, source_url: str, source_label: str | None = None) -> pd.DataFrame:
    if PdfReader is None:
        return source_frame_from_records([])
    reader = PdfReader(BytesIO(content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return parse_auction_text(text, source_url, source_label)


def parse_auction_text(text: str, source_url: str, source_label: str | None = None) -> pd.DataFrame:
    row_records = _parse_numbered_auction_rows(text, source_url, source_label)
    if row_records:
        return source_frame_from_records(row_records)

    chunks = []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        window = " ".join(lines[index : index + 3])
        if has_solar_keyword(window):
            chunks.append(window)
    records: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for index, chunk in enumerate(dict.fromkeys(chunks)):
        company_name = extract_company(chunk)
        registry_code = extract_registry_code(chunk)
        capacity = parse_power_mw(chunk, require_unit=True)
        if not (company_name or registry_code or capacity):
            continue
        address = None
        project_name = _project_name(chunk, company_name, address)
        records.append(
            {
                "source_type": "renewable_auction",
                "source_id": stable_source_id("AUCTION", source_url, index, company_name, registry_code, capacity),
                "project_name": project_name,
                "company_name": company_name,
                "company_registry_code": registry_code,
                "status": "planned",
                "installed_capacity_mw": None,
                "estimated_capacity_mw": capacity,
                "county": None,
                "municipality": None,
                "settlement": None,
                "address": address,
                "cadastral_unit": extract_cadastral_unit(chunk),
                "latitude": None,
                "longitude": None,
                "source_url": source_url,
                "document_url": source_url,
                "record_updated_at": today,
                "notes": valid_text(source_label),
                "raw_payload": {"source_label": source_label, "text": chunk},
            }
        )
    return source_frame_from_records(records)


def _parse_numbered_auction_rows(text: str, source_url: str, source_label: str | None = None) -> list[dict[str, Any]]:
    normalized = text.replace("\xa0", " ")
    chunks = re.split(r"\n(?=\d+\.\s+)", normalized)
    records: list[dict[str, Any]] = []
    today = date.today().isoformat()
    for index, chunk in enumerate(chunks):
        one_line = re.sub(r"\s+", " ", chunk).strip()
        if not re.match(r"^\d+\.\s+", one_line):
            continue
        if not has_solar_keyword(one_line):
            continue
        registry_code = extract_registry_code(one_line)
        if not registry_code:
            continue
        company_name = extract_company(one_line)
        if not company_name:
            company_match = re.match(r"^\d+\.\s+(.+?)\s+\d{8}\b", one_line)
            company_name = company_match.group(1).strip(" ,.;") if company_match else None
        cadastral_unit = extract_cadastral_unit(one_line)
        if not company_name and not cadastral_unit:
            continue
        records.append(
            {
                "source_type": "renewable_auction",
                "source_id": stable_source_id("AUCTION", source_url, index, company_name, registry_code, cadastral_unit),
                "project_name": f"{company_name} vähempakkumise päikeseprojekt" if company_name else "Vähempakkumise päikeseprojekt",
                "company_name": company_name,
                "company_registry_code": registry_code,
                "status": "planned",
                "installed_capacity_mw": None,
                "estimated_capacity_mw": None,
                "county": None,
                "municipality": None,
                "settlement": None,
                "address": None,
                "cadastral_unit": cadastral_unit,
                "latitude": None,
                "longitude": None,
                "source_url": source_url,
                "document_url": source_url,
                "record_updated_at": today,
                "notes": valid_text(source_label),
                "raw_payload": {"source_label": source_label, "text": one_line},
            }
        )
    return records


def _fetch_url_records(session: requests.Session, url: str, label: str | None = None) -> pd.DataFrame:
    timeout = get_public_source_timeout_seconds()
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    if "pdf" in content_type or url.lower().endswith(".pdf"):
        return parse_auction_pdf_bytes(response.content, url, label or url)
    if url.lower().endswith((".xlsx", ".xls")):
        records: list[pd.DataFrame] = []
        tables = pd.read_excel(BytesIO(response.content), sheet_name=None, dtype=object)
        for sheet_name, table in tables.items():
            records.append(parse_auction_table(table, url, f"{label or url} / {sheet_name}"))
        return pd.concat(records, ignore_index=True) if records else source_frame_from_records([])
    if "riigiteataja.ee/akt/" in url:
        soup = BeautifulSoup(response.text, "html.parser")
        frames = []
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"])
            if "aktilisa" not in href:
                continue
            annex_url = urljoin(url, href.split("#", 1)[0])
            try:
                frames.append(_fetch_url_records(session, annex_url, label or url))
            except (requests.RequestException, ValueError, OSError):
                continue
        if frames:
            return pd.concat(frames, ignore_index=True)
    tables = pd.read_html(response.text)
    frames = [parse_auction_table(table, url, label or url) for table in tables]
    return pd.concat(frames, ignore_index=True) if frames else source_frame_from_records([])


def _discover_result_links(html: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    links: list[tuple[str, str]] = []
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"])
        label = anchor.get_text(" ", strip=True) or href
        combined = fold_text(f"{label} {href}")
        if not any(term in combined for term in ("vahempakk", "auction", "taastuv", "renewable", "riigiteataja")):
            continue
        if not re.search(r"\.(pdf|xlsx?|html?)(?:$|\?)", href, flags=re.IGNORECASE) and "riigiteataja.ee" not in href:
            continue
        links.append((label, urljoin(ELERING_RESULTS_URL, href)))
    return links


def _manual_seed_urls() -> list[str]:
    if not RENEWABLE_AUCTION_URLS_PATH.exists():
        return []
    return [
        line.strip()
        for line in RENEWABLE_AUCTION_URLS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _fetch_live_records() -> pd.DataFrame:
    session = requests.Session()
    timeout = get_public_source_timeout_seconds()

    frames = []
    try:
        response = session.get(ELERING_RESULTS_URL, timeout=timeout)
        response.raise_for_status()
        try:
            frames.extend(parse_auction_table(table, ELERING_RESULTS_URL, "Elering results") for table in pd.read_html(response.text))
        except (ImportError, ValueError):
            pass
        for label, url in _discover_result_links(response.text):
            try:
                frames.append(_fetch_url_records(session, url, label))
            except (requests.RequestException, ImportError, ValueError, OSError):
                continue
    except requests.RequestException:
        pass
    for url in DEFAULT_RESULT_URLS + _manual_seed_urls():
        try:
            frames.append(_fetch_url_records(session, url, url))
        except (requests.RequestException, ImportError, ValueError, OSError):
            continue
    if not frames:
        return source_frame_from_records([])
    frame = pd.concat(frames, ignore_index=True)
    return frame.drop_duplicates(subset=["source_type", "source_id"]).reset_index(drop=True)


def load_renewable_auction_records() -> pd.DataFrame:
    if not get_live_public_source_fetch_enabled():
        return read_source_cache(RENEWABLE_AUCTION_CACHE_PATH)
    try:
        frame = _fetch_live_records()
    except requests.RequestException:
        return read_source_cache(RENEWABLE_AUCTION_CACHE_PATH)
    if not frame.empty:
        write_source_cache(RENEWABLE_AUCTION_CACHE_PATH, frame)
    return frame if not frame.empty else read_source_cache(RENEWABLE_AUCTION_CACHE_PATH)
