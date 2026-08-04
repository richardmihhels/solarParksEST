import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  ApiError,
  exportUrl,
  fetchHealth,
  fetchPark,
  fetchParks,
  fetchSources,
  fetchStats,
  parksEndpoint,
} from "./api";
import { DataPipeline } from "./components/DataPipeline";
import { DetailPanel } from "./components/DetailPanel";
import { FilterSidebar } from "./components/FilterSidebar";
import { MapView } from "./components/MapView";
import { StatsPanel } from "./components/StatsPanel";
import type {
  FilterState,
  HealthResponse,
  ParkDetail,
  ParkSummary,
  RequestMeta,
  RequestTrace,
  SourcesResponse,
  StatsResponse,
} from "./types";

const DEFAULT_FILTERS: FilterState = {
  search: "",
  status: [],
  minCapacity: "",
  maxCapacity: "",
  county: "",
  municipality: "",
  dataSource: [],
};

type ResourceName = "health" | "sources" | "stats" | "parks" | "detail";

function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debouncedValue, setDebouncedValue] = useState(value);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedValue(value), delayMs);
    return () => window.clearTimeout(timer);
  }, [delayMs, value]);

  return debouncedValue;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "An unexpected request error occurred.";
}

function App() {
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS);
  const [parks, setParks] = useState<ParkSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [sources, setSources] = useState<SourcesResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [selectedParkId, setSelectedParkId] = useState<string | null>(null);
  const [selectedPark, setSelectedPark] = useState<ParkDetail | null>(null);
  const [errors, setErrors] = useState<Partial<Record<ResourceName, string>>>({});
  const [loading, setLoading] = useState<Record<ResourceName, boolean>>({
    health: true,
    sources: true,
    stats: true,
    parks: true,
    detail: false,
  });
  const [traces, setTraces] = useState<RequestTrace[]>([]);
  const [refreshKey, setRefreshKey] = useState(0);

  const traceSequence = useRef(0);
  const activeRequests = useRef<Partial<Record<ResourceName, number>>>({});
  const debouncedFilters = useDebouncedValue(filters, 300);

  const beginTrace = useCallback((resource: ResourceName, label: string, endpoint: string) => {
    const id = ++traceSequence.current;
    const trace: RequestTrace = { id, label, endpoint, status: "loading", startedAt: performance.now() };
    activeRequests.current[resource] = id;
    setLoading((current) => ({ ...current, [resource]: true }));
    setErrors((current) => ({ ...current, [resource]: undefined }));
    setTraces((current) => [trace, ...current].slice(0, 10));
    return id;
  }, []);

  const completeTrace = useCallback((resource: ResourceName, id: number, meta: RequestMeta, recordCount?: number) => {
    if (activeRequests.current[resource] === id) {
      setLoading((current) => ({ ...current, [resource]: false }));
    }
    setTraces((current) => current.map((trace) => trace.id === id ? {
      ...trace,
      endpoint: meta.endpoint,
      status: "success",
      completedAt: performance.now(),
      durationMs: meta.durationMs,
      responseStatus: meta.status,
      requestId: meta.requestId,
      pageCount: meta.pageCount,
      recordCount,
    } : trace));
  }, []);

  const failTrace = useCallback((resource: ResourceName, id: number, error: unknown) => {
    if (activeRequests.current[resource] === id) {
      setLoading((current) => ({ ...current, [resource]: false }));
      setErrors((current) => ({ ...current, [resource]: errorMessage(error) }));
    }
    setTraces((current) => current.map((trace) => trace.id === id ? {
      ...trace,
      status: "error",
      completedAt: performance.now(),
      durationMs: performance.now() - trace.startedAt,
      responseStatus: error instanceof ApiError ? error.status : undefined,
      message: errorMessage(error),
    } : trace));
  }, []);

  const cancelTrace = useCallback((id: number) => {
    setTraces((current) => current.filter((trace) => trace.id !== id));
  }, []);

  useEffect(() => {
    const controller = new AbortController();

    const healthTrace = beginTrace("health", "Service health", "/health");
    fetchHealth(controller.signal)
      .then((result) => {
        setHealth(result.data);
        completeTrace("health", healthTrace, result.meta);
      })
      .catch((error) => isAbortError(error) ? cancelTrace(healthTrace) : failTrace("health", healthTrace, error));

    const sourcesTrace = beginTrace("sources", "Source metadata", "/sources");
    fetchSources(controller.signal)
      .then((result) => {
        setSources(result.data);
        const records = result.data.sources.reduce((sum, source) => sum + source.record_count, 0);
        completeTrace("sources", sourcesTrace, result.meta, records);
      })
      .catch((error) => isAbortError(error) ? cancelTrace(sourcesTrace) : failTrace("sources", sourcesTrace, error));

    const statsTrace = beginTrace("stats", "Portfolio statistics", "/stats");
    fetchStats(controller.signal)
      .then((result) => {
        setStats(result.data);
        completeTrace("stats", statsTrace, result.meta, result.data.total_known_parks);
      })
      .catch((error) => isAbortError(error) ? cancelTrace(statsTrace) : failTrace("stats", statsTrace, error));

    return () => controller.abort();
  }, [beginTrace, cancelTrace, completeTrace, failTrace, refreshKey]);

  useEffect(() => {
    const controller = new AbortController();
    const endpoint = parksEndpoint(debouncedFilters);
    const trace = beginTrace("parks", "Filtered projects", endpoint);

    fetchParks(debouncedFilters, controller.signal)
      .then((result) => {
        setParks(result.data.items);
        setTotal(result.data.total);
        completeTrace("parks", trace, result.meta, result.data.total);
      })
      .catch((error) => isAbortError(error) ? cancelTrace(trace) : failTrace("parks", trace, error));

    return () => controller.abort();
  }, [beginTrace, cancelTrace, completeTrace, debouncedFilters, failTrace, refreshKey]);

  useEffect(() => {
    if (!selectedParkId) {
      setSelectedPark(null);
      setLoading((current) => ({ ...current, detail: false }));
      return;
    }

    const controller = new AbortController();
    const endpoint = `/parks/${selectedParkId}`;
    const trace = beginTrace("detail", "Project evidence", endpoint);
    setSelectedPark(null);

    fetchPark(selectedParkId, controller.signal)
      .then((result) => {
        setSelectedPark(result.data);
        completeTrace("detail", trace, result.meta, 1);
      })
      .catch((error) => isAbortError(error) ? cancelTrace(trace) : failTrace("detail", trace, error));

    return () => controller.abort();
  }, [beginTrace, cancelTrace, completeTrace, failTrace, refreshKey, selectedParkId]);

  const selectedPreview = useMemo(
    () => parks.find((park) => park.id === selectedParkId) ?? null,
    [parks, selectedParkId],
  );
  const isSyncing = Object.values(loading).some(Boolean);
  const visibleErrors = Object.entries(errors).filter((entry): entry is [string, string] => Boolean(entry[1]));

  const refreshAll = () => setRefreshKey((value) => value + 1);

  return (
    <div className="app-shell">
      <FilterSidebar
        filters={filters}
        onFiltersChange={setFilters}
        sources={sources}
        parks={parks}
        total={total}
        selectedParkId={selectedParkId}
        isLoading={loading.parks}
        onSelectPark={setSelectedParkId}
        onClearFilters={() => setFilters(DEFAULT_FILTERS)}
        exportCsvUrl={exportUrl("csv", debouncedFilters)}
        exportGeoJsonUrl={exportUrl("geojson", debouncedFilters)}
      />

      <main className="main-panel">
        <header className="top-bar">
          <div>
            <p className="eyebrow">Public infrastructure intelligence · Estonia</p>
            <h2>From fragmented records to one verifiable map.</h2>
            <p className="top-bar-copy">Search grid, permit, and registry evidence with every result traceable to its source.</p>
          </div>
          <div className="source-pills" aria-label="Connected data sources">
            {(sources?.sources ?? []).map((source) => (
              <span key={source.name} className="source-pill"><i />{source.name.toUpperCase()}<small>{source.access_mode}</small></span>
            ))}
          </div>
        </header>

        <DataPipeline traces={traces} health={health} sources={sources?.sources} isSyncing={isSyncing} onRefresh={refreshAll} />

        {visibleErrors.length > 0 && (
          <div className="error-banner" role="alert">
            <div><strong>Some live data could not be loaded.</strong><span>{visibleErrors.map(([resource, message]) => `${resource}: ${message}`).join(" · ")}</span></div>
            <button type="button" onClick={refreshAll}>Try again</button>
          </div>
        )}

        <StatsPanel stats={stats} sources={sources?.sources} loading={loading.stats || loading.sources} />

        <section className="map-panel">
          <MapView parks={parks} selectedParkId={selectedParkId} onSelectPark={setSelectedParkId} loading={loading.parks} />
        </section>
      </main>

      <DetailPanel
        park={selectedPark}
        preview={selectedPreview}
        loading={loading.detail}
        error={errors.detail}
        onClose={() => setSelectedParkId(null)}
      />
    </div>
  );
}

export default App;
