import type { SourceInfo, StatsResponse } from "../types";

interface StatsPanelProps {
  stats?: StatsResponse | null;
  sources?: SourceInfo[];
  loading?: boolean;
}

const numberFormatter = new Intl.NumberFormat("en-GB");

export function StatsPanel({ stats, sources, loading = false }: StatsPanelProps) {
  if (!stats) {
    return (
      <section className="stats-panel stats-loading" aria-label="Loading portfolio statistics">
        {[0, 1, 2, 3].map((item) => <div key={item} className="stat-card skeleton-card"><span /><strong /></div>)}
      </section>
    );
  }

  return (
    <section className={`stats-panel ${loading ? "is-refreshing" : ""}`}>
      <div className="stats-grid">
        <div className="stat-card">
          <div className="stat-top"><span>Known projects</span><i className="stat-icon">#</i></div>
          <strong>{numberFormatter.format(stats.total_known_parks)}</strong>
          <small>Merged master records</small>
        </div>
        <div className="stat-card">
          <div className="stat-top"><span>Tracked capacity</span><i className="stat-icon">MW</i></div>
          <strong>{numberFormatter.format(Math.round(stats.total_known_mw))}<em> MW</em></strong>
          <small>Installed or estimated</small>
        </div>
        <div className="stat-card">
          <div className="stat-top"><span>Data confidence</span><i className="stat-icon">✓</i></div>
          <strong>{stats.average_confidence_score.toFixed(0)}<em>/100</em></strong>
          <small>Average evidence score</small>
        </div>
        <div className="stat-card">
          <div className="stat-top"><span>Source records</span><i className="stat-icon">↗</i></div>
          <strong>{numberFormatter.format((sources ?? []).reduce((sum, source) => sum + source.record_count, 0))}</strong>
          <small>Updated {stats.latest_update_date ?? "date unavailable"}</small>
        </div>
      </div>
    </section>
  );
}
