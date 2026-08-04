import { startTransition } from "react";

import type { FilterState, ParkSummary, SourcesResponse, Status } from "../types";

const STATUS_LABELS: Record<Status, string> = {
  active: "Active",
  planned: "Planned",
  permitted: "Permitted",
  under_construction: "Under construction",
  unknown: "Unknown",
};

interface FilterSidebarProps {
  filters: FilterState;
  onFiltersChange: (next: FilterState) => void;
  sources?: SourcesResponse | null;
  parks: ParkSummary[];
  total: number;
  onSelectPark: (parkId: string) => void;
  selectedParkId?: string | null;
  isLoading?: boolean;
  onClearFilters: () => void;
  exportCsvUrl: string;
  exportGeoJsonUrl: string;
}

export function FilterSidebar({
  filters,
  onFiltersChange,
  sources,
  parks,
  total,
  onSelectPark,
  selectedParkId,
  isLoading = false,
  onClearFilters,
  exportCsvUrl,
  exportGeoJsonUrl,
}: FilterSidebarProps) {
  const activeFilterCount = filters.status.length + filters.dataSource.length
    + Number(Boolean(filters.search)) + Number(Boolean(filters.minCapacity))
    + Number(Boolean(filters.maxCapacity)) + Number(Boolean(filters.county))
    + Number(Boolean(filters.municipality));

  const update = <K extends keyof FilterState>(key: K, value: FilterState[K]) => {
    startTransition(() => {
      onFiltersChange({ ...filters, [key]: value });
    });
  };

  const toggleFromArray = (key: "status" | "dataSource", value: string) => {
    const current = filters[key];
    const exists = current.includes(value as never);
    const next = exists ? current.filter((item) => item !== value) : [...current, value];
    update(key, next as FilterState[typeof key]);
  };

  return (
    <aside className="sidebar">
      <div className="brand-card">
        <div className="brand-mark" aria-hidden="true"><span /><i /></div>
        <div>
          <p className="eyebrow">Estonia energy intelligence</p>
          <h1>Solar Atlas<span className="brand-dot">.</span></h1>
        </div>
        <p className="brand-copy">
          One evidence-backed view of Estonia’s solar development landscape.
        </p>
      </div>

      <div className="filter-heading">
        <div>
          <span>Explore projects</span>
          <small>Filter results via the live API</small>
        </div>
        {activeFilterCount > 0 && (
          <button type="button" className="clear-button" onClick={onClearFilters}>Clear {activeFilterCount}</button>
        )}
      </div>

      <div className="search-field">
        <span aria-hidden="true">⌕</span>
        <label className="sr-only" htmlFor="search">Search projects</label>
        <input
          id="search"
          className="text-input"
          placeholder="Search park, company or place…"
          value={filters.search}
          onChange={(event) => update("search", event.target.value)}
        />
      </div>

      <div className="filter-group">
        <div className="field-heading"><span className="field-label">Project status</span><small>{filters.status.length || "Any"}</small></div>
        <div className="chip-grid">
          {sources?.available_filters.statuses.map((statusValue) => (
            <button
              key={statusValue}
              type="button"
              className={`filter-chip ${filters.status.includes(statusValue) ? "active" : ""}`}
              onClick={() => toggleFromArray("status", statusValue)}
              aria-pressed={filters.status.includes(statusValue)}
            >
              {STATUS_LABELS[statusValue]}
            </button>
          ))}
        </div>
      </div>

      <div className="filter-group">
        <span className="field-label">Capacity range <small>MW</small></span>
        <div className="capacity-grid">
          <input
            className="text-input"
            inputMode="decimal"
            type="number"
            min="0"
            placeholder="Min"
            value={filters.minCapacity}
            onChange={(event) => update("minCapacity", event.target.value)}
          />
          <input
            className="text-input"
            inputMode="decimal"
            type="number"
            min="0"
            placeholder="Max"
            value={filters.maxCapacity}
            onChange={(event) => update("maxCapacity", event.target.value)}
          />
        </div>
      </div>

      <div className="filter-group location-group">
        <span className="field-label">Location</span>
        <label className="sr-only" htmlFor="county">County</label>
        <select id="county" className="text-input" value={filters.county} onChange={(event) => update("county", event.target.value)}>
          <option value="">All counties</option>
          {sources?.available_filters.counties.map((county) => <option key={county} value={county}>{county}</option>)}
        </select>
        <label className="sr-only" htmlFor="municipality">Municipality</label>
        <select id="municipality" className="text-input" value={filters.municipality} onChange={(event) => update("municipality", event.target.value)}>
          <option value="">All municipalities</option>
          {sources?.available_filters.municipalities.map((municipality) => <option key={municipality} value={municipality}>{municipality}</option>)}
        </select>
      </div>

      <div className="filter-group">
        <span className="field-label">Source Evidence</span>
        <div className="chip-grid">
          {sources?.available_filters.data_sources.map((sourceName) => (
            <button
              key={sourceName}
              type="button"
              className={`filter-chip ${filters.dataSource.includes(sourceName) ? "active" : ""}`}
              onClick={() => toggleFromArray("dataSource", sourceName)}
              aria-pressed={filters.dataSource.includes(sourceName)}
            >
              {sourceName.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      <div className="result-section">
        <div className="result-summary">
          <div>
            <strong>{isLoading ? "Updating…" : `${total.toLocaleString()} projects`}</strong>
            <span>{sources?.data_freshness ? `Data through ${sources.data_freshness}` : "Checking freshness…"}</span>
          </div>
          <span className={`result-live ${isLoading ? "is-loading" : ""}`}><i /> Live</span>
        </div>

        <div className={`park-list ${isLoading ? "is-loading" : ""}`}>
          {!isLoading && parks.length === 0 && (
            <div className="empty-results"><strong>No projects found</strong><span>Try clearing one or more filters.</span></div>
          )}
          {parks.map((park) => {
            const evidenceCount = [park.source_elering_id, park.source_kotkas_id, park.source_ehr_id].filter(Boolean).length;
            return (
              <button
                key={park.id}
                type="button"
                className={`park-card ${selectedParkId === park.id ? "is-selected" : ""}`}
                onClick={() => onSelectPark(park.id)}
              >
                <div className="park-card-header">
                  <strong>{park.canonical_name}</strong>
                  <span className={`status-dot status-${park.status}`}><i />{STATUS_LABELS[park.status]}</span>
                </div>
                <div className="park-card-meta">
                  <span>{park.municipality ?? park.county ?? "Location unknown"}</span>
                  <span className="meta-separator">•</span>
                  <strong>{park.installed_capacity_mw ?? park.estimated_capacity_mw ?? "—"} MW</strong>
                </div>
                <div className="park-card-footer">
                  <span>{park.company_name ?? "Operator not listed"}</span>
                  <span>{evidenceCount || 1} source{evidenceCount === 1 ? "" : "s"} →</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      <div className="export-row">
        <a className="primary-button" href={exportCsvUrl} download>
          <span>↓</span> CSV
        </a>
        <a className="secondary-button" href={exportGeoJsonUrl} download>
          <span>↓</span> GeoJSON
        </a>
      </div>
    </aside>
  );
}
