from __future__ import annotations

from copy import deepcopy
from typing import Any

import requests


EHR_PUBLIC_API_BASE_URL = "https://livekluster.ehr.ee/api/av/v1"
EHR_REPORTS_ENDPOINT = f"{EHR_PUBLIC_API_BASE_URL}/alus/reports"
EHR_PUBLIC_REPORT_SCHEMA_URL = f"{EHR_PUBLIC_API_BASE_URL}/reports/eh_ehitised"
EHR_BUILDING_API_BASE_URL = "https://livekluster.ehr.ee/api/building"
EHR_BUILDING_SEARCH_ENDPOINT = f"{EHR_BUILDING_API_BASE_URL}/v2/buildingSearch"
EHR_BUILDING_DATA_ENDPOINT = f"{EHR_BUILDING_API_BASE_URL}/v3/buildingData"

EHR_SOLAR_USAGE_CODE = "23026"
EHR_SOLAR_USAGE_LABEL = "Päikeseelektrijaama rajatis"
EHR_ACTIVE_STATUS_CODE = "EHITIS_SEISUND_OLEMA"
EHR_UNDER_CONSTRUCTION_STATUS_CODE = "EHITIS_SEISUND_PYSTI"
EHR_PLANNED_STATUS_CODE = "EHITIS_SEISUND_KAVAN"
EHR_POWER_TKOOD = "23102"
EHR_POWER_TKOOD_LABEL = "Võimsus (kW)"
EHR_SOLAR_BUILDING_TYPE = "R"

EHR_COUNTY_CODE_TO_NAME = {
    "37": "Harju maakond",
    "39": "Hiiu maakond",
    "45": "Ida-Viru maakond",
    "50": "Jõgeva maakond",
    "52": "Järva maakond",
    "56": "Lääne maakond",
    "60": "Lääne-Viru maakond",
    "64": "Põlva maakond",
    "68": "Pärnu maakond",
    "71": "Rapla maakond",
    "74": "Saare maakond",
    "79": "Tartu maakond",
    "81": "Valga maakond",
    "84": "Viljandi maakond",
    "87": "Võru maakond",
}

EHR_REPORT_BLUEPRINTS: tuple[dict[str, str], ...] = (
    {"report_code": "eh_ehitised"},
    {"report_code": "ehitise_ruumikuju"},
    {"report_code": "eh_tehna", "tkood": EHR_POWER_TKOOD},
)


def normalize_county_codes(values: list[str] | None) -> list[str] | None:
    if not values:
        return None

    name_to_code = {name.casefold(): code for code, name in EHR_COUNTY_CODE_TO_NAME.items()}
    codes: list[str] = []
    for raw_value in values:
        value = raw_value.strip()
        if not value:
            continue
        if value in EHR_COUNTY_CODE_TO_NAME:
            codes.append(value)
            continue
        code = name_to_code.get(value.casefold())
        if code:
            codes.append(code)
            continue
        raise ValueError(
            f"Unsupported county filter: {raw_value}. "
            "Use a county EHAK code or the full county name."
        )
    return codes or None


def build_public_report_requests(
    email_address: str,
    *,
    county_filters: list[str] | None = None,
    active_only: bool = True,
) -> list[dict[str, str]]:
    if not email_address.strip():
        raise ValueError("EHR public report requests require a notification email address.")

    county_codes = normalize_county_codes(county_filters)
    base_payloads: list[dict[str, str]] = []
    for blueprint in EHR_REPORT_BLUEPRINTS:
        payload = {
            "email_address": email_address.strip(),
            "kaos": EHR_SOLAR_USAGE_CODE,
            "rajatis_hoone": "R",
            **blueprint,
        }
        if active_only:
            payload["seisund"] = EHR_ACTIVE_STATUS_CODE
        base_payloads.append(payload)

    if not county_codes:
        return base_payloads

    partitioned_payloads: list[dict[str, str]] = []
    for county_code in county_codes:
        for payload in base_payloads:
            request_payload = deepcopy(payload)
            request_payload["county"] = county_code
            partitioned_payloads.append(request_payload)
    return partitioned_payloads


def county_names() -> list[str]:
    return list(EHR_COUNTY_CODE_TO_NAME.values())


def build_building_search_payload(
    county_name: str,
    *,
    status_codes: list[str] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "buildingLocation": county_name,
        "buildingName": "",
        "buildingStates": status_codes or [],
        "buildingType": [EHR_SOLAR_BUILDING_TYPE],
        "purposeOfUse": [EHR_SOLAR_USAGE_CODE],
        "ownershipType": [],
    }
    return payload


def build_building_data_url(ehr_code: str) -> str:
    return f"{EHR_BUILDING_DATA_ENDPOINT}?ehr_code={ehr_code}&json=true"


def submit_public_report_request(
    payload: dict[str, str],
    *,
    session: requests.Session | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    http = session or requests.Session()
    response = http.post(
        EHR_REPORTS_ENDPOINT,
        json=payload,
        headers={"Content-Type": "application/json"},
        timeout=timeout,
    )
    response.raise_for_status()

    data = response.json()
    if isinstance(data, dict):
        data["_request_payload"] = payload
    return data
