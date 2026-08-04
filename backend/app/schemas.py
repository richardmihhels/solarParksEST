from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceLink(BaseModel):
    source_type: str
    source_id: str
    source_url: str | None = None
    document_url: str | None = None
    last_seen_date: date | None = None
    raw_table: str | None = None
    is_mock: bool | None = None


class ParkSummary(BaseModel):
    id: str
    canonical_name: str
    company_name: str | None = None
    status: str
    installed_capacity_mw: float | None = None
    estimated_capacity_mw: float | None = None
    county: str | None = None
    municipality: str | None = None
    settlement: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    confidence_score: int
    last_updated_date: date | None = None
    source_elering_id: str | None = None
    source_kotkas_id: str | None = None
    source_ehr_id: str | None = None


class ParkDetail(ParkSummary):
    alternative_names: list[str] = Field(default_factory=list)
    company_registry_code: str | None = None
    address: str | None = None
    cadastral_unit: str | None = None
    geometry: dict[str, Any] | None = None
    source_links: list[SourceLink] = Field(default_factory=list)
    first_seen_date: date | None = None
    notes: str | None = None


class ParkListResponse(BaseModel):
    items: list[ParkSummary]
    page: int
    page_size: int
    total: int


class CountyCapacityStat(BaseModel):
    county: str
    total_mw: float


class StatusCountStat(BaseModel):
    status: str
    total_projects: int


class StatsResponse(BaseModel):
    total_known_parks: int
    total_known_mw: float
    average_confidence_score: float
    latest_update_date: date | None = None
    mw_by_county: list[CountyCapacityStat]
    parks_by_status: list[StatusCountStat]


class SourceInfo(BaseModel):
    name: str
    access_mode: str
    record_count: int
    last_update: date | None = None
    access_notes: str


class AvailableFilters(BaseModel):
    statuses: list[str]
    counties: list[str]
    municipalities: list[str]
    data_sources: list[str]


class SourcesResponse(BaseModel):
    data_freshness: date | None = None
    sources: list[SourceInfo]
    available_filters: AvailableFilters


class HealthResponse(BaseModel):
    status: Literal["ok"]
    database: Literal["connected"]
    service: str
    version: str
    checked_at: datetime
