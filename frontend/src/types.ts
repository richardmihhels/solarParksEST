export type Status = "active" | "planned" | "permitted" | "under_construction" | "unknown";

export interface SourceLink {
  source_type: string;
  source_id: string;
  source_url?: string | null;
  document_url?: string | null;
  last_seen_date?: string | null;
  raw_table?: string | null;
  is_mock?: boolean | null;
}

export interface ParkSummary {
  id: string;
  canonical_name: string;
  company_name?: string | null;
  status: Status;
  installed_capacity_mw?: number | null;
  estimated_capacity_mw?: number | null;
  county?: string | null;
  municipality?: string | null;
  settlement?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  confidence_score: number;
  last_updated_date?: string | null;
  source_elering_id?: string | null;
  source_kotkas_id?: string | null;
  source_ehr_id?: string | null;
}

export interface ParkDetail extends ParkSummary {
  alternative_names: string[];
  company_registry_code?: string | null;
  address?: string | null;
  cadastral_unit?: string | null;
  geometry?: {
    type: string;
    coordinates?: unknown;
    geometries?: unknown[];
  } | null;
  source_links: SourceLink[];
  first_seen_date?: string | null;
  notes?: string | null;
}

export interface ParkListResponse {
  items: ParkSummary[];
  page: number;
  page_size: number;
  total: number;
}

export interface CountyCapacityStat {
  county: string;
  total_mw: number;
}

export interface StatusCountStat {
  status: Status;
  total_projects: number;
}

export interface StatsResponse {
  total_known_parks: number;
  total_known_mw: number;
  average_confidence_score: number;
  latest_update_date?: string | null;
  mw_by_county: CountyCapacityStat[];
  parks_by_status: StatusCountStat[];
}

export interface SourceInfo {
  name: string;
  access_mode: string;
  record_count: number;
  last_update?: string | null;
  access_notes: string;
}

export interface AvailableFilters {
  statuses: Status[];
  counties: string[];
  municipalities: string[];
  data_sources: string[];
}

export interface SourcesResponse {
  data_freshness?: string | null;
  sources: SourceInfo[];
  available_filters: AvailableFilters;
}

export interface FilterState {
  search: string;
  status: Status[];
  minCapacity: string;
  maxCapacity: string;
  county: string;
  municipality: string;
  dataSource: string[];
}

export interface HealthResponse {
  status: "ok";
  database: "connected";
  service: string;
  version: string;
  checked_at: string;
}

export interface RequestMeta {
  endpoint: string;
  status: number;
  durationMs: number;
  fetchedAt: string;
  requestId?: string;
  pageCount?: number;
}

export interface ApiResult<T> {
  data: T;
  meta: RequestMeta;
}

export type RequestTraceStatus = "loading" | "success" | "error" | "cancelled";

export interface RequestTrace {
  id: number;
  label: string;
  endpoint: string;
  status: RequestTraceStatus;
  startedAt: number;
  completedAt?: number;
  durationMs?: number;
  responseStatus?: number;
  recordCount?: number;
  pageCount?: number;
  requestId?: string;
  message?: string;
}
