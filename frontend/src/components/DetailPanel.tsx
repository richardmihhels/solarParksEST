import type { ParkDetail, ParkSummary } from "../types";

interface DetailPanelProps {
  park?: ParkDetail | null;
  preview?: ParkSummary | null;
  loading?: boolean;
  error?: string | null;
  onClose: () => void;
}

export function DetailPanel({ park, preview, loading = false, error, onClose }: DetailPanelProps) {
  const displayPark = park ?? preview;

  if (!displayPark) {
    return null;
  }

  const capacity = displayPark.installed_capacity_mw ?? displayPark.estimated_capacity_mw;

  return (
    <aside className="detail-panel" aria-label={`${displayPark.canonical_name} details`}>
      <div className="detail-hero">
        <button type="button" className="detail-close" onClick={onClose} aria-label="Close project details">×</button>
        <p className="eyebrow">Project evidence</p>
        <div className="detail-title-row">
          <h2>{displayPark.canonical_name}</h2>
          <span className={`status-dot status-${displayPark.status}`}><i />{displayPark.status.replace("_", " ")}</span>
        </div>
        <p>{displayPark.company_name ?? "Operator not listed in the source records"}</p>
        <div className="detail-highlight-grid">
          <div><strong>{capacity ?? "—"}</strong><span>MW capacity</span></div>
          <div><strong>{displayPark.confidence_score}</strong><span>confidence / 100</span></div>
          <div><strong>{[displayPark.source_elering_id, displayPark.source_kotkas_id, displayPark.source_ehr_id].filter(Boolean).length || 1}</strong><span>linked sources</span></div>
        </div>
      </div>

      {loading && <div className="detail-fetching"><i className="request-spinner" /> Fetching full record from <code>/parks/{displayPark.id}</code></div>}
      {error && <div className="detail-error">{error}</div>}

      {park && <>
      <div className="detail-section-heading"><span>Registry details</span><small>Normalized master record</small></div>

      <div className="detail-grid">
        <div>
          <span className="detail-label">Registry code</span>
          <strong>{park.company_registry_code ?? "Not available"}</strong>
        </div>
        <div>
          <span className="detail-label">Cadastral unit</span>
          <strong>{park.cadastral_unit ?? "Not available"}</strong>
        </div>
        <div>
          <span className="detail-label">Installed capacity</span>
          <strong>{park.installed_capacity_mw != null ? `${park.installed_capacity_mw} MW` : "Not reported"}</strong>
        </div>
        <div>
          <span className="detail-label">Estimated capacity</span>
          <strong>{park.estimated_capacity_mw != null ? `${park.estimated_capacity_mw} MW` : "Not reported"}</strong>
        </div>
        <div className="detail-grid-wide">
          <span className="detail-label">Address / location</span>
          <strong>{park.address ?? (`${park.settlement ?? ""} ${park.municipality ?? ""}`.trim() || "Not available")}</strong>
        </div>
        <div>
          <span className="detail-label">Coordinates</span>
          <strong>
            {park.latitude != null && park.longitude != null ? `${park.latitude.toFixed(5)}, ${park.longitude.toFixed(5)}` : "Not available"}
          </strong>
        </div>
        <div>
          <span className="detail-label">Last verified</span>
          <strong>{park.last_updated_date ?? "Not available"}</strong>
        </div>
      </div>

      {park.alternative_names.length > 0 && (
        <section className="detail-section">
          <h3>Alternative names</h3>
          <div className="tag-row">
            {park.alternative_names.map((name) => (
              <span key={name} className="source-tag">
                {name}
              </span>
            ))}
          </div>
        </section>
      )}

      <section className="detail-section">
        <div className="detail-section-heading"><span>Evidence trail</span><small>{park.source_links.length} linked records</small></div>
        <div className="source-list">
          {park.source_links.length === 0 && <p className="muted-copy">No deep links are available for this record.</p>}
          {park.source_links.map((source) => (
            <div key={`${source.source_type}-${source.source_id}`} className="source-item">
              <div>
                <span className="source-name"><i />{source.source_type.toUpperCase()} {source.is_mock && <em>demo</em>}</span>
                <code>{source.source_id}</code>
                {source.last_seen_date && <small>Seen {source.last_seen_date}</small>}
              </div>
              <div className="source-actions">
                {source.source_url && (
                  <a href={source.source_url} target="_blank" rel="noreferrer">
                    Open ↗
                  </a>
                )}
                {source.document_url && (
                  <a href={source.document_url} target="_blank" rel="noreferrer">
                    Doc ↗
                  </a>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {park.notes && (
        <section className="detail-section detail-notes">
          <h3>Notes</h3>
          <p>{park.notes}</p>
        </section>
      )}
      </>}
    </aside>
  );
}
