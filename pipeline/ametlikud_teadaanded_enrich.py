from __future__ import annotations

import re
import warnings
from datetime import date
from typing import Any
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from pipeline.config import (
    AMETLIKUD_TEADAANDED_CACHE_PATH,
    AMETLIKUD_TEADAANDED_URLS_PATH,
    get_ametlikud_teadaanded_years,
    get_live_public_source_fetch_enabled,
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


BASE_URL = "https://www.ametlikudteadaanded.ee/ee"
NOTICE_PATHS = [
    "-/keskkonnamoju-hindamine/keskkonnamoju-strateegilise-hindamise-algatamata-jatmine",
    "-/keskkonnamoju-hindamine/keskkonnamoju-strateegilise-hindamise-algatamine",
    "-/keskkonnamoju-hindamine/keskkonnamoju-hindamise-algatamata-jatmine",
    "-/keskkonnamoju-hindamine/keskkonnamoju-hindamise-algatamine",
    "-/planeeringud/detailplaneeringu-algatamise-teade",
    "-/planeeringud/detailplaneeringu-kehtestamise-teade",
    "-/planeeringud/detailplaneeringu-vastuvotmise-teade",
]
KEYWORDS = ("päikesepark", "päikeseelektrijaam", "päikeseenergia", "solar park", "solar plant")


def _keyword_context(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    lowered = normalized.casefold()
    for keyword in KEYWORDS:
        index = lowered.find(keyword.casefold())
        if index >= 0:
            start = max(0, index - 450)
            end = min(len(normalized), index + 700)
            return normalized[start:end]
    return normalized[:1200]


def _project_name(text: str, company_name: str | None) -> str:
    match = re.search(r"([A-ZÕÄÖÜa-zõäöü0-9 .'-]{2,100}päikese(?:park|elektrijaam)[^,.;\n]*)", text)
    if match:
        return re.sub(r"\s+", " ", match.group(1)).strip(" ,.;")
    if company_name:
        return f"{company_name} päikesepark"
    return "Päikesepark"


def _status_from_text(text: str) -> str:
    lowered = text.casefold()
    if "kehtestamise" in lowered or "kehtestati" in lowered:
        return "permitted"
    if "vastuvõtmise" in lowered or "vastuvotmise" in lowered:
        return "planned"
    if "algatamata" in lowered:
        return "planned"
    if "algatamise" in lowered or "algatati" in lowered:
        return "planned"
    return "planned"


def parse_notice_text(text: str, source_url: str, notice_id: str | None = None) -> dict[str, Any] | None:
    if not has_solar_keyword(text):
        return None
    context = _keyword_context(text)
    company_name = extract_company(context)
    registry_code = extract_registry_code(context)
    capacity = parse_power_mw(context, require_unit=True)
    cadastral_unit = extract_cadastral_unit(context)
    if not company_name:
        registry_code = None
    if not (company_name or capacity or cadastral_unit):
        return None
    return {
        "source_type": "ametlikud_teadaanded",
        "source_id": notice_id or stable_source_id("AT", source_url, context[:120]),
        "project_name": _project_name(context, company_name),
        "company_name": company_name,
        "company_registry_code": registry_code,
        "status": _status_from_text(text),
        "installed_capacity_mw": None,
        "estimated_capacity_mw": capacity,
        "county": None,
        "municipality": None,
        "settlement": None,
        "address": None,
        "cadastral_unit": cadastral_unit,
        "latitude": None,
        "longitude": None,
        "source_url": source_url,
        "document_url": source_url,
        "record_updated_at": date.today().isoformat(),
        "notes": "Ametlikud Teadaanded keyword match",
        "raw_payload": {"notice_id": notice_id, "context": context},
    }


def _notice_chunks(content: str, source_url: str) -> list[tuple[str, str]]:
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(content, "html.parser")
    chunks: list[tuple[str, str]] = []
    for tag in soup.find_all(["teadaanne", "announcement", "item", "entry"]):
        text = tag.get_text(" ", strip=True)
        if not text:
            continue
        notice_id = None
        link = tag.find("link")
        if link:
            notice_id = valid_text(link.get_text(" ", strip=True))
        chunks.append((notice_id or stable_source_id("AT", source_url, len(chunks)), text))
    if chunks:
        return chunks
    if source_url.rstrip("/").endswith("/xml"):
        return []
    text = soup.get_text(" ", strip=True)
    return [(stable_source_id("AT", source_url, text[:120]), text)] if text else []


def _records_from_url(session: requests.Session, url: str) -> list[dict[str, Any]]:
    response = session.get(url, timeout=get_public_source_timeout_seconds())
    response.raise_for_status()
    records: list[dict[str, Any]] = []
    for notice_id, text in _notice_chunks(response.text, url):
        record = parse_notice_text(text, url, notice_id)
        if record:
            records.append(record)
    return records


def _seed_urls() -> list[str]:
    if not AMETLIKUD_TEADAANDED_URLS_PATH.exists():
        return []
    return [
        line.strip()
        for line in AMETLIKUD_TEADAANDED_URLS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _uri_urls() -> list[str]:
    years = get_ametlikud_teadaanded_years() or [date.today().year]
    urls = []
    for year in years:
        for path in NOTICE_PATHS:
            urls.append(f"{BASE_URL}/{quote(path, safe='-/')}/{year}/xml")
    return urls


def _fetch_live_records() -> list[dict[str, Any]]:
    session = requests.Session()
    records: list[dict[str, Any]] = []
    for url in _uri_urls() + _seed_urls():
        try:
            records.extend(_records_from_url(session, url))
        except requests.RequestException:
            continue
    deduped = {}
    for record in records:
        deduped[(record["source_type"], record["source_id"])] = record
    return list(deduped.values())


def load_ametlikud_teadaanded_records():
    if not get_live_public_source_fetch_enabled():
        return read_source_cache(AMETLIKUD_TEADAANDED_CACHE_PATH)
    records = _fetch_live_records()
    frame = source_frame_from_records(records)
    write_source_cache(AMETLIKUD_TEADAANDED_CACHE_PATH, frame)
    return frame
