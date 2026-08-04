import { getApiBaseUrl } from "../api";
import type { HealthResponse, RequestTrace, SourceInfo } from "../types";

interface DataPipelineProps {
  traces: RequestTrace[];
  health?: HealthResponse | null;
  sources?: SourceInfo[];
  isSyncing: boolean;
  onRefresh: () => void;
}

function traceSummary(trace: RequestTrace) {
  if (trace.status === "loading") return "In flight";
  if (trace.status === "error") return trace.message ?? "Request failed";

  const parts = [trace.durationMs !== undefined ? `${trace.durationMs.toFixed(0)} ms` : null];
  if (trace.recordCount !== undefined) parts.push(`${trace.recordCount.toLocaleString()} rows`);
  if (trace.pageCount && trace.pageCount > 1) parts.push(`${trace.pageCount} pages`);
  return parts.filter(Boolean).join(" · ");
}

export function DataPipeline({ traces, health, sources, isSyncing, onRefresh }: DataPipelineProps) {
  const visibleTraces = traces.filter((trace) => trace.status !== "cancelled").slice(0, 4);

  return (
    <section className="pipeline-panel" aria-label="Live API request activity">
      <div className="pipeline-overview">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Under the hood</p>
            <h3>Live data pipeline</h3>
          </div>
          <span className={`live-badge ${health ? "is-online" : ""}`}>
            <span className="live-dot" />
            {health ? "API online" : isSyncing ? "Connecting" : "Offline"}
          </span>
        </div>

        <div className="pipeline-flow" aria-label="React client connects to FastAPI and PostGIS">
          <div className="pipeline-node">
            <span className="node-icon">UI</span>
            <div><strong>React client</strong><small>Abortable fetch</small></div>
          </div>
          <span className={`flow-connector ${isSyncing ? "is-active" : ""}`} aria-hidden="true"><i /></span>
          <div className="pipeline-node">
            <span className="node-icon node-icon-api">API</span>
            <div><strong>FastAPI</strong><small>Typed REST</small></div>
          </div>
          <span className={`flow-connector ${isSyncing ? "is-active" : ""}`} aria-hidden="true"><i /></span>
          <div className="pipeline-node">
            <span className="node-icon node-icon-db">DB</span>
            <div><strong>PostGIS</strong><small>{sources?.length ?? 0} source feeds</small></div>
          </div>
        </div>

        <div className="pipeline-footer">
          <code title={getApiBaseUrl()}>{getApiBaseUrl()}</code>
          <button type="button" className="refresh-button" onClick={onRefresh} disabled={isSyncing}>
            <span className={isSyncing ? "spin" : ""}>↻</span>
            {isSyncing ? "Syncing" : "Refetch all"}
          </button>
        </div>
      </div>

      <div className="request-console" aria-live="polite">
        <div className="console-header">
          <span><i className="terminal-dot red" /><i className="terminal-dot amber" /><i className="terminal-dot green" /></span>
          <strong>Network activity</strong>
          <span>{visibleTraces.filter((trace) => trace.status === "loading").length} active</span>
        </div>
        <div className="request-list">
          {visibleTraces.length === 0 && <p className="console-empty">Waiting for the first request…</p>}
          {visibleTraces.map((trace) => (
            <div key={trace.id} className={`request-row request-${trace.status}`}>
              <span className="method-badge">GET</span>
              <div className="request-copy">
                <code title={trace.endpoint}>{trace.endpoint}</code>
                <small>{traceSummary(trace)}</small>
              </div>
              <span className="request-code">
                {trace.status === "loading" ? <i className="request-spinner" /> : trace.responseStatus ?? "ERR"}
              </span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
