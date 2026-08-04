import type {
  ApiResult,
  FilterState,
  HealthResponse,
  ParkDetail,
  ParkListResponse,
  RequestMeta,
  SourcesResponse,
  StatsResponse,
} from "./types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/$/, "");
const DEFAULT_PAGE_SIZE = 500;

export class ApiError extends Error {
  status?: number;
  endpoint: string;

  constructor(message: string, endpoint: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.endpoint = endpoint;
    this.status = status;
  }
}

function appendMany(searchParams: URLSearchParams, key: string, values: string[]) {
  values.forEach((value) => searchParams.append(key, value));
}

export function filtersToQuery(filters: FilterState): string {
  const searchParams = new URLSearchParams();
  if (filters.search.trim()) {
    searchParams.set("search", filters.search.trim());
  }
  appendMany(searchParams, "status", filters.status);
  appendMany(searchParams, "data_source", filters.dataSource);
  if (filters.minCapacity) {
    searchParams.set("min_capacity", filters.minCapacity);
  }
  if (filters.maxCapacity) {
    searchParams.set("max_capacity", filters.maxCapacity);
  }
  if (filters.county) {
    searchParams.set("county", filters.county);
  }
  if (filters.municipality) {
    searchParams.set("municipality", filters.municipality);
  }
  return searchParams.toString();
}

async function request<T>(path: string, signal?: AbortSignal): Promise<ApiResult<T>> {
  const startedAt = performance.now();
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      signal,
      headers: { Accept: "application/json" },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new ApiError("The API could not be reached. Check that the backend is running.", path);
  }

  if (!response.ok) {
    let detail = `The API returned ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: string };
      detail = body.detail ?? detail;
    } catch {
      // Keep the status-based message for non-JSON responses.
    }
    throw new ApiError(detail, path, response.status);
  }

  const data = (await response.json()) as T;
  const clientDuration = performance.now() - startedAt;
  const serverTimingHeader = response.headers.get("X-Response-Time");
  const serverDuration = serverTimingHeader ? Number(serverTimingHeader.replace("ms", "")) : Number.NaN;
  const meta: RequestMeta = {
    endpoint: path,
    status: response.status,
    durationMs: Number.isFinite(serverDuration) ? serverDuration : clientDuration,
    fetchedAt: new Date().toISOString(),
    requestId: response.headers.get("X-Request-ID") ?? undefined,
  };

  return { data, meta };
}

export async function fetchParks(filters: FilterState, signal?: AbortSignal): Promise<ApiResult<ParkListResponse>> {
  const query = filtersToQuery(filters);
  const items: ParkListResponse["items"] = [];
  let page = 1;
  let total = 0;
  let latestMeta: RequestMeta | null = null;
  const startedAt = performance.now();

  while (true) {
    const pageQuery = new URLSearchParams(query);
    pageQuery.set("page", String(page));
    pageQuery.set("page_size", String(DEFAULT_PAGE_SIZE));

    const response = await request<ParkListResponse>(`/parks?${pageQuery.toString()}`, signal);
    latestMeta = response.meta;
    items.push(...response.data.items);
    total = response.data.total;

    if (items.length >= total || response.data.items.length === 0) {
      return {
        data: {
          items,
          total,
          page: 1,
          page_size: items.length,
        },
        meta: {
          ...(latestMeta as RequestMeta),
          endpoint: parksEndpoint(filters),
          durationMs: performance.now() - startedAt,
          pageCount: page,
        },
      };
    }

    page += 1;
  }
}

export async function fetchPark(parkId: string, signal?: AbortSignal): Promise<ApiResult<ParkDetail>> {
  return request<ParkDetail>(`/parks/${parkId}`, signal);
}

export async function fetchStats(signal?: AbortSignal): Promise<ApiResult<StatsResponse>> {
  return request<StatsResponse>("/stats", signal);
}

export async function fetchSources(signal?: AbortSignal): Promise<ApiResult<SourcesResponse>> {
  return request<SourcesResponse>("/sources", signal);
}

export async function fetchHealth(signal?: AbortSignal): Promise<ApiResult<HealthResponse>> {
  return request<HealthResponse>("/health", signal);
}

export function parksEndpoint(filters: FilterState): string {
  const query = filtersToQuery(filters);
  return query ? `/parks?${query}` : "/parks";
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

export function exportUrl(format: "csv" | "geojson", filters: FilterState): string {
  const query = filtersToQuery(filters);
  return `${API_BASE_URL}/export/${format}?${query}`;
}
