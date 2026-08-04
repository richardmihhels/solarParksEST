from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from pyproj import Transformer
from shapely.geometry import shape as shapely_shape

from pipeline.config import (
    EHR_OFFICIAL_CACHE_PATH,
    MANUAL_DATA_DIR,
    MANUAL_SOURCE_DIRS,
    MOCK_DATA_DIR,
    get_connector_mode,
    get_ehr_cache_max_age_hours,
)
from pipeline.ehr_public import (
    EHR_BUILDING_SEARCH_ENDPOINT,
    EHR_COUNTY_CODE_TO_NAME,
    EHR_POWER_TKOOD,
    EHR_PUBLIC_REPORT_SCHEMA_URL,
    EHR_SOLAR_USAGE_CODE,
    build_building_data_url,
    build_building_search_payload,
    county_names,
)


REQUEST_TIMEOUT_SECONDS = 60
USER_AGENT = "solarparks-estonia-mvp/0.1"


class EhrConnector:
    source_name = "ehr"

    def __init__(self, mode: str | None = None) -> None:
        self.mode = (mode or get_connector_mode(self.source_name)).lower()
        self._transformer = Transformer.from_crs("EPSG:3301", "EPSG:4326", always_xy=True)

    def fetch(self) -> pd.DataFrame:
        if self.mode == "mock":
            return self._load_mock()
        if self.mode == "manual":
            return self._load_manual()
        if self.mode == "official":
            return self._load_official()
        raise ValueError(f"Unsupported EHR mode: {self.mode}")

    def _load_mock(self) -> pd.DataFrame:
        return self._load_csv(MOCK_DATA_DIR / "ehr_structures.csv", is_mock=True)

    def _load_manual(self) -> pd.DataFrame:
        source_dir = MANUAL_SOURCE_DIRS[self.source_name]
        if self._find_export_files(source_dir, "eh_ehitised"):
            return self._load_public_exports(source_dir)
        return self._load_csv(MANUAL_DATA_DIR / "ehr_manual.csv", is_mock=False)

    def _load_official(self) -> pd.DataFrame:
        if self._cache_is_fresh(EHR_OFFICIAL_CACHE_PATH):
            return self._load_cached_official(EHR_OFFICIAL_CACHE_PATH)

        try:
            frame = self._fetch_official_live()
        except Exception:
            if EHR_OFFICIAL_CACHE_PATH.exists():
                return self._load_cached_official(EHR_OFFICIAL_CACHE_PATH)
            raise

        self._write_cached_official(frame, EHR_OFFICIAL_CACHE_PATH)
        return frame

    def _load_csv(self, path: Path, *, is_mock: bool) -> pd.DataFrame:
        if not path.exists():
            raise FileNotFoundError(
                f"EHR input file not found: {path}. "
                "Create the manual import file or use SOURCE_UPDATE_MODE=mock."
            )
        frame = self._read_csv(path)
        extracted_at = datetime.now(timezone.utc).isoformat()
        frame = frame.rename(columns={"structure_name": "project_name"})
        frame["source"] = self.source_name
        frame["status_raw"] = frame["permit_status"]
        frame["phase_raw"] = frame["permit_status"]
        frame["connection_point"] = None
        frame["commissioning_date"] = None
        frame["document_url"] = None
        frame["record_updated_at"] = frame["permit_date"]
        frame["access_mode"] = self.mode
        frame["is_mock"] = is_mock
        frame["extracted_at"] = extracted_at
        frame["raw_payload"] = frame.apply(lambda row: row.to_dict(), axis=1)
        return frame

    def _load_cached_official(self, path: Path) -> pd.DataFrame:
        frame = self._read_csv(path)
        if "raw_payload" in frame.columns:
            frame["raw_payload"] = frame["raw_payload"].apply(self._deserialize_json)
        if "is_mock" in frame.columns:
            frame["is_mock"] = frame["is_mock"].apply(lambda value: str(value).strip().lower() == "true")
        for column in ["installed_capacity_mw", "estimated_capacity_mw", "latitude", "longitude"]:
            if column in frame.columns:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")
        if "raw_payload" in frame.columns:
            repaired_capacity = frame.apply(self._repair_cached_capacity, axis=1)
            missing_installed = frame["installed_capacity_mw"].isna()
            frame.loc[missing_installed, "installed_capacity_mw"] = repaired_capacity[missing_installed]
            missing_estimated = frame["estimated_capacity_mw"].isna()
            frame.loc[missing_estimated, "estimated_capacity_mw"] = repaired_capacity[missing_estimated]
        return frame

    def _write_cached_official(self, frame: pd.DataFrame, path: Path) -> None:
        export_frame = frame.copy()
        export_frame["raw_payload"] = export_frame["raw_payload"].apply(
            lambda value: json.dumps(value, ensure_ascii=False)
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        export_frame.to_csv(path, index=False)

    def _repair_cached_capacity(self, row: pd.Series) -> float | None:
        payload = row.get("raw_payload") if "raw_payload" in row else None
        if not isinstance(payload, dict):
            return None
        return self._extract_capacity_from_technical(self._extract_technical_rows(payload.get("building_data")))

    def _cache_is_fresh(self, path: Path) -> bool:
        if not path.exists():
            return False
        max_age_hours = get_ehr_cache_max_age_hours()
        if max_age_hours <= 0:
            return False
        modified_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        return modified_at >= datetime.now(timezone.utc) - timedelta(hours=max_age_hours)

    def _read_csv(self, path: Path) -> pd.DataFrame:
        frame = pd.read_csv(path)
        if len(frame.columns) == 1 and ";" in str(frame.columns[0]):
            frame = pd.read_csv(path, sep=";")
        return frame

    def _find_export_files(self, directory: Path, prefix: str) -> list[Path]:
        return sorted(path for path in directory.glob(f"{prefix}*.csv") if path.is_file())

    def _load_export_frame(self, directory: Path, prefix: str) -> pd.DataFrame:
        paths = self._find_export_files(directory, prefix)
        if not paths:
            return pd.DataFrame()
        frames = [self._read_csv(path) for path in paths]
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    @staticmethod
    def _deserialize_json(value: Any) -> Any:
        if value is None or pd.isna(value):
            return {}
        if isinstance(value, (dict, list)):
            return value
        text = str(value).strip()
        if not text:
            return {}
        return json.loads(text)

    @staticmethod
    def _normalize_identifier(value: Any) -> str | None:
        if value is None or pd.isna(value):
            return None
        text = str(value).strip()
        if not text:
            return None
        if text.endswith(".0"):
            text = text[:-2]
        return text

    @classmethod
    def _normalize_identifier_series(cls, series: pd.Series) -> pd.Series:
        return series.apply(cls._normalize_identifier)

    @staticmethod
    def _first_non_empty(*values: Any) -> Any:
        for value in values:
            if value is None or pd.isna(value):
                continue
            if isinstance(value, str) and not value.strip():
                continue
            return value
        return None

    @staticmethod
    def _parse_numeric(value: Any) -> float | None:
        if value is None or pd.isna(value):
            return None
        text = str(value).strip().replace(",", ".")
        if not text:
            return None
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        if not match:
            return None
        try:
            return float(match.group(0))
        except ValueError:
            return None

    @classmethod
    def _normalize_date_text(cls, value: Any) -> str | None:
        if value is None or pd.isna(value):
            return None
        text = str(value).strip()
        if not text:
            return None
        if re.fullmatch(r"\d{4}", text):
            return f"{text}-01-01"
        normalized = text.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(normalized).date().isoformat()
        except ValueError:
            pass
        try:
            return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
        except ValueError:
            return None

    def _geometry_lookup(self, frame: pd.DataFrame) -> pd.DataFrame:
        if frame.empty or "ehit_id" not in frame.columns:
            return pd.DataFrame(columns=["ehit_id_key", "latitude", "longitude", "raw_geometry"])

        geometry = frame.copy()
        geometry["ehit_id_key"] = self._normalize_identifier_series(geometry["ehit_id"])
        geometry["point_x"] = pd.to_numeric(geometry.get("viitepunkt_x"), errors="coerce")
        geometry["point_y"] = pd.to_numeric(geometry.get("viitepunkt_y"), errors="coerce")
        transformed = geometry.apply(
            lambda row: self._extract_manual_export_coordinates(row),
            axis=1,
            result_type="expand",
        )
        if not transformed.empty:
            transformed.columns = ["latitude", "longitude"]
            geometry[["latitude", "longitude"]] = transformed
        geometry = geometry.dropna(subset=["ehit_id_key"]).copy()
        geometry["raw_geometry"] = geometry.apply(lambda row: row.to_dict(), axis=1)
        geometry = geometry.drop_duplicates(subset=["ehit_id_key"], keep="last")
        return geometry[["ehit_id_key", "latitude", "longitude", "raw_geometry"]]

    def _technical_lookup(self, frame: pd.DataFrame) -> pd.DataFrame:
        if frame.empty or "ehit_id" not in frame.columns:
            return pd.DataFrame(columns=["ehit_id_key", "installed_capacity_mw", "raw_technical"])

        technical = frame.copy()
        technical["ehit_id_key"] = self._normalize_identifier_series(technical["ehit_id"])
        technical = technical[technical.apply(self._is_power_technical_row, axis=1)].copy()
        technical["installed_capacity_mw"] = technical.apply(
            lambda row: self._extract_capacity_from_technical_row(row.to_dict()),
            axis=1,
        )
        technical = technical.dropna(subset=["ehit_id_key"]).copy()
        technical["raw_row"] = technical.apply(lambda row: row.to_dict(), axis=1)

        grouped_rows: list[dict[str, Any]] = []
        for ehit_id, group in technical.groupby("ehit_id_key", dropna=True):
            valid_capacity = group[group["installed_capacity_mw"].notna()]
            installed_capacity_mw = (
                round(float(valid_capacity["installed_capacity_mw"].max()), 3)
                if not valid_capacity.empty
                else None
            )
            grouped_rows.append(
                {
                    "ehit_id_key": ehit_id,
                    "installed_capacity_mw": installed_capacity_mw,
                    "raw_technical": group["raw_row"].tolist(),
                }
            )

        return pd.DataFrame(
            grouped_rows,
            columns=["ehit_id_key", "installed_capacity_mw", "raw_technical"],
        )

    def _request_json(
        self,
        session: requests.Session,
        method: str,
        url: str,
        *,
        json_payload: dict[str, Any] | None = None,
    ) -> Any:
        response = session.request(
            method,
            url,
            json=json_payload,
            headers={"Content-Type": "application/json"},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()

    def _fetch_official_live(self) -> pd.DataFrame:
        extracted_at = datetime.now(timezone.utc).isoformat()
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT})

        search_rows: dict[str, dict[str, Any]] = {}
        for county_name in county_names():
            payload = build_building_search_payload(county_name)
            data = self._request_json(session, "POST", EHR_BUILDING_SEARCH_ENDPOINT, json_payload=payload)
            if not isinstance(data, list):
                raise RuntimeError(f"Unexpected EHR search response for {county_name}: {data}")
            for row in data:
                ehr_code = self._normalize_identifier(row.get("ehrCode"))
                if ehr_code:
                    search_rows[ehr_code] = row

        records: list[dict[str, Any]] = []
        for ehr_code, search_row in sorted(search_rows.items()):
            detail_url = build_building_data_url(ehr_code)
            detail_payload: dict[str, Any] | None = None
            try:
                detail_payload = self._request_json(session, "GET", detail_url)
            except requests.RequestException:
                detail_payload = None
            records.append(
                self._build_official_record(
                    ehr_code=ehr_code,
                    search_row=search_row,
                    detail_payload=detail_payload,
                    extracted_at=extracted_at,
                )
            )

        return pd.DataFrame(records)

    def _iter_dicts(self, value: Any):
        if isinstance(value, dict):
            yield value
            for item in value.values():
                yield from self._iter_dicts(item)
            return
        if isinstance(value, list):
            for item in value:
                yield from self._iter_dicts(item)

    def _extract_technical_rows(self, detail_payload: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not detail_payload:
            return []
        rows = []
        for item in self._iter_dicts(detail_payload):
            technical_row = item.get("tehnilineNaitaja")
            if isinstance(technical_row, dict):
                rows.append(technical_row)
            elif isinstance(technical_row, list):
                rows.extend(row for row in technical_row if isinstance(row, dict))
        return rows

    def _is_power_technical_row(self, row: dict[str, Any] | pd.Series) -> bool:
        tena_id = self._normalize_identifier(
            self._first_non_empty(
                row.get("tenaId"),
                row.get("tena_id"),
                row.get("tkood"),
                row.get("t_kood"),
            )
        )
        if tena_id == EHR_POWER_TKOOD:
            return True

        label = " ".join(
            str(value)
            for value in [
                row.get("klNimetus"),
                row.get("kl_nimetus"),
                row.get("nimetus"),
                row.get("tehniline_naitaja"),
            ]
            if value is not None and not pd.isna(value) and str(value).strip()
        ).casefold()
        return "võims" in label

    def _extract_capacity_from_technical_row(self, row: dict[str, Any]) -> float | None:
        raw_value = self._first_non_empty(row.get("lisavaartus"), row.get("lisa_vaartus"))
        numeric_value = self._parse_numeric(raw_value)
        if numeric_value is None:
            return None
        tena_id = self._normalize_identifier(
            self._first_non_empty(
                row.get("tenaId"),
                row.get("tena_id"),
                row.get("tkood"),
                row.get("t_kood"),
            )
        )
        if tena_id == EHR_POWER_TKOOD:
            return round(numeric_value / 1000, 3)
        return round(numeric_value / 1000 if numeric_value > 50 else numeric_value, 3)

    def _extract_capacity_from_technical(self, technical_rows: list[dict[str, Any]]) -> float | None:
        capacities: list[float] = []
        for row in technical_rows:
            if not self._is_power_technical_row(row):
                continue
            capacity = self._extract_capacity_from_technical_row(row)
            if capacity is not None:
                capacities.append(capacity)

        return round(max(capacities), 3) if capacities else None

    def _extract_address_parts(
        self,
        detail_payload: dict[str, Any] | None,
        search_row: dict[str, Any],
    ) -> dict[str, Any]:
        ehitis = (detail_payload or {}).get("ehitis") or {}
        andmed = ehitis.get("ehitiseAndmed") or {}
        kujud = (ehitis.get("ehitiseKujud") or {}).get("ruumikuju") or []
        first_shape = kujud[0] if kujud else {}
        shape_addresses = ((first_shape.get("ehitiseKujuAadressid") or {}).get("aadress")) or []
        first_shape_address = shape_addresses[0] if shape_addresses else {}
        raw_address = self._first_non_empty(
            andmed.get("taisaadress"),
            first_shape.get("taisaadress"),
            first_shape_address.get("taisaadress"),
            ((search_row.get("buildingAddress") or [None])[0]),
        )

        county = self._first_non_empty(first_shape_address.get("tase1_nimetus"))
        municipality = self._first_non_empty(first_shape_address.get("tase2_nimetus"))
        settlement = self._first_non_empty(first_shape_address.get("tase3_nimetus"))

        if raw_address and (county is None or municipality is None or settlement is None):
            parts = [part.strip() for part in str(raw_address).split(",") if part.strip()]
            if county is None and len(parts) >= 1:
                county = parts[0]
            if municipality is None and len(parts) >= 2:
                municipality = parts[1]
            if settlement is None and len(parts) >= 3:
                settlement = parts[2]

        cadastral_rows = ((ehitis.get("ehitiseKatastriyksused") or {}).get("ehitiseKatastriyksus")) or []
        cadastral_unit = None
        if cadastral_rows:
            cadastral_unit = self._first_non_empty(cadastral_rows[0].get("katastritunnus"))

        return {
            "county": county,
            "municipality": municipality,
            "settlement": settlement,
            "address": raw_address,
            "cadastral_unit": cadastral_unit,
            "shape": first_shape,
        }

    def _extract_coordinates(self, shape: dict[str, Any]) -> tuple[float | None, float | None]:
        point_x = self._parse_numeric(shape.get("viitepunktX"))
        point_y = self._parse_numeric(shape.get("viitepunktY"))
        latitude, longitude = self._transform_point(point_x, point_y)
        if latitude is not None and longitude is not None:
            return latitude, longitude
        return self._transform_geometry_centroid(shape.get("geometry"))

    def _extract_manual_export_coordinates(self, row: pd.Series) -> tuple[float | None, float | None]:
        latitude, longitude = self._transform_point(row.get("point_x"), row.get("point_y"))
        if latitude is not None and longitude is not None:
            return latitude, longitude
        geometry_value = row.get("geometry")
        if isinstance(geometry_value, str) and geometry_value.strip():
            try:
                geometry_value = json.loads(geometry_value)
            except json.JSONDecodeError:
                geometry_value = None
        return self._transform_geometry_centroid(geometry_value)

    def _transform_point(self, point_x: Any, point_y: Any) -> tuple[float | None, float | None]:
        numeric_x = self._parse_numeric(point_x)
        numeric_y = self._parse_numeric(point_y)
        if numeric_x is None or numeric_y is None:
            return None, None
        longitude, latitude = self._transformer.transform(numeric_x, numeric_y)
        return round(latitude, 6), round(longitude, 6)

    def _transform_geometry_centroid(self, geometry_value: Any) -> tuple[float | None, float | None]:
        if not geometry_value:
            return None, None
        try:
            centroid = shapely_shape(geometry_value).centroid
        except Exception:
            return None, None
        return self._transform_point(centroid.x, centroid.y)

    def _build_official_record(
        self,
        *,
        ehr_code: str,
        search_row: dict[str, Any],
        detail_payload: dict[str, Any] | None,
        extracted_at: str,
    ) -> dict[str, Any]:
        ehitis = (detail_payload or {}).get("ehitis") or {}
        andmed = ehitis.get("ehitiseAndmed") or {}
        technical_rows = self._extract_technical_rows(detail_payload)
        address_parts = self._extract_address_parts(detail_payload, search_row)
        latitude, longitude = self._extract_coordinates(address_parts["shape"])

        installed_capacity_mw = self._extract_capacity_from_technical(technical_rows)
        status_raw = self._first_non_empty(
            andmed.get("seisund"),
            ((search_row.get("buildingState") or {}).get("code")),
        )
        use_purpose = self._first_non_empty(
            andmed.get("kaosIdTxt"),
            ((search_row.get("purposeOfUse") or {}).get("value")),
        )
        record_updated_at = self._first_non_empty(
            self._normalize_date_text(andmed.get("verTekkAeg")),
            self._normalize_date_text(address_parts["shape"].get("date_updated")),
            self._normalize_date_text(address_parts["shape"].get("geom_updated")),
            self._normalize_date_text(search_row.get("firstUseDate")),
        )
        permit_date = self._first_non_empty(
            self._normalize_date_text(andmed.get("esmaneKasutus")),
            self._normalize_date_text(search_row.get("firstUseDate")),
            record_updated_at,
        )
        project_name = self._first_non_empty(
            andmed.get("nimetus"),
            address_parts["shape"].get("nimetus"),
            search_row.get("buildingName"),
            address_parts["address"],
        )

        return {
            "source_id": ehr_code,
            "project_name": project_name,
            "company_name": None,
            "company_registry_code": None,
            "registry_code": ehr_code,
            "permit_status": status_raw,
            "use_purpose": use_purpose,
            "installed_capacity_mw": installed_capacity_mw,
            "estimated_capacity_mw": installed_capacity_mw,
            "county": address_parts["county"],
            "municipality": address_parts["municipality"],
            "settlement": address_parts["settlement"],
            "address": address_parts["address"],
            "cadastral_unit": address_parts["cadastral_unit"],
            "latitude": latitude,
            "longitude": longitude,
            "permit_date": permit_date,
            "source_url": build_building_data_url(ehr_code),
            "source": self.source_name,
            "status_raw": status_raw,
            "phase_raw": status_raw,
            "connection_point": None,
            "commissioning_date": self._normalize_date_text(search_row.get("firstUseDate")),
            "document_url": None,
            "record_updated_at": record_updated_at,
            "access_mode": self.mode,
            "is_mock": False,
            "extracted_at": extracted_at,
            "raw_payload": {
                "building_search": search_row,
                "building_data": detail_payload,
            },
        }

    def _load_public_exports(self, directory: Path) -> pd.DataFrame:
        base = self._load_export_frame(directory, "eh_ehitised")
        if base.empty:
            raise FileNotFoundError(
                "EHR manual mode expected `eh_ehitised*.csv` under "
                f"{directory}, but no matching files were found."
            )

        geometry = self._geometry_lookup(self._load_export_frame(directory, "ehitise_ruumikuju"))
        technical = self._technical_lookup(self._load_export_frame(directory, "eh_tehna"))

        base = base.copy()
        base["ehit_id_key"] = self._normalize_identifier_series(base["id"])

        if "kaos_id_peamine" in base.columns:
            base = base[
                base["kaos_id_peamine"].astype(str).str.strip().eq(EHR_SOLAR_USAGE_CODE)
            ].copy()
        if "rajatis_hoone" in base.columns:
            base = base[
                base["rajatis_hoone"].astype(str).str.strip().str.upper().eq("R")
            ].copy()

        if base.empty:
            return pd.DataFrame(
                columns=[
                    "source_id",
                    "project_name",
                    "company_name",
                    "company_registry_code",
                    "registry_code",
                    "permit_status",
                    "use_purpose",
                    "installed_capacity_mw",
                    "estimated_capacity_mw",
                    "county",
                    "municipality",
                    "settlement",
                    "address",
                    "cadastral_unit",
                    "latitude",
                    "longitude",
                    "permit_date",
                    "source_url",
                    "source",
                    "status_raw",
                    "phase_raw",
                    "connection_point",
                    "commissioning_date",
                    "document_url",
                    "record_updated_at",
                    "access_mode",
                    "is_mock",
                    "extracted_at",
                    "raw_payload",
                ]
            )

        base["raw_base"] = base.apply(lambda row: row.to_dict(), axis=1)
        base = base.merge(geometry, on="ehit_id_key", how="left")
        base = base.merge(technical, on="ehit_id_key", how="left")

        extracted_at = datetime.now(timezone.utc).isoformat()
        records: list[dict[str, Any]] = []
        for record in base.to_dict(orient="records"):
            payload = {
                "eh_ehitised": record.get("raw_base"),
                "ehitise_ruumikuju": record.get("raw_geometry"),
                "eh_tehna": record.get("raw_technical"),
            }
            payload = {key: value for key, value in payload.items() if value not in (None, [], {})}

            county_value = self._first_non_empty(record.get("maakond"))
            county = EHR_COUNTY_CODE_TO_NAME.get(str(county_value), county_value)
            name = self._first_non_empty(record.get("nimetus"), record.get("lahiaadress"), record.get("taisaadress"))
            address = self._first_non_empty(record.get("taisaadress"), record.get("lahiaadress"))

            records.append(
                {
                    "source_id": self._first_non_empty(record.get("ehr_kood"), record.get("id")),
                    "project_name": name,
                    "company_name": None,
                    "company_registry_code": None,
                    "registry_code": record.get("ehr_kood"),
                    "permit_status": record.get("seisund"),
                    "use_purpose": record.get("kaos_id_peamine"),
                    "installed_capacity_mw": record.get("installed_capacity_mw"),
                    "estimated_capacity_mw": record.get("installed_capacity_mw"),
                    "county": county,
                    "municipality": self._first_non_empty(record.get("omavalitsus")),
                    "settlement": None,
                    "address": address,
                    "cadastral_unit": None,
                    "latitude": record.get("latitude"),
                    "longitude": record.get("longitude"),
                    "permit_date": self._first_non_empty(record.get("date_updated"), record.get("geom_updated")),
                    "source_url": EHR_PUBLIC_REPORT_SCHEMA_URL,
                    "source": self.source_name,
                    "status_raw": record.get("seisund"),
                    "phase_raw": record.get("seisund"),
                    "connection_point": None,
                    "commissioning_date": None,
                    "document_url": None,
                    "record_updated_at": self._first_non_empty(record.get("date_updated"), record.get("geom_updated")),
                    "access_mode": self.mode,
                    "is_mock": False,
                    "extracted_at": extracted_at,
                    "raw_payload": payload,
                }
            )

        return pd.DataFrame(records)


def fetch_ehr(mode: str | None = None) -> pd.DataFrame:
    return EhrConnector(mode=mode).fetch()
