import { useEffect } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";

import type { ParkSummary, Status } from "../types";

const STATUS_COLORS: Record<Status, string> = {
  active: "#157f3f",
  planned: "#d17f00",
  permitted: "#2364aa",
  under_construction: "#a43d2f",
  unknown: "#6f6f6f",
};

interface MapViewProps {
  parks: ParkSummary[];
  selectedParkId?: string | null;
  onSelectPark: (parkId: string) => void;
  loading?: boolean;
}

function SelectionController({ park }: { park?: ParkSummary }) {
  const map = useMap();

  useEffect(() => {
    if (park?.latitude != null && park.longitude != null) {
      map.flyTo([park.latitude, park.longitude], Math.max(map.getZoom(), 10), { duration: 0.8 });
    }
  }, [map, park]);

  return null;
}

export function MapView({ parks, selectedParkId, onSelectPark, loading = false }: MapViewProps) {
  const mappedParks = parks.filter((park) => park.latitude != null && park.longitude != null);
  const selectedPark = mappedParks.find((park) => park.id === selectedParkId);

  return (
    <div className="map-wrap">
      <div className="map-toolbar">
        <div>
          <span className="map-kicker">Geospatial index</span>
          <strong>Estonia project map</strong>
        </div>
        <span className="mapped-count"><i />{mappedParks.length} mapped</span>
      </div>
      <div className="map-legend" aria-label="Project status legend">
        {(Object.keys(STATUS_COLORS) as Status[]).slice(0, 4).map((status) => (
          <span key={status}><i style={{ background: STATUS_COLORS[status] }} />{status.replace("_", " ")}</span>
        ))}
      </div>
      {loading && <div className="map-loading"><i className="request-spinner" /> Updating map results</div>}

      <MapContainer center={[58.7, 25.3]} zoom={8} minZoom={6} className="map-canvas" preferCanvas>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <SelectionController park={selectedPark} />

        {mappedParks.map((park) => {
          const capacity = park.installed_capacity_mw ?? park.estimated_capacity_mw ?? 0;
          const radius = Math.min(14, 6 + Math.sqrt(capacity) * 0.75);
          return (
          <CircleMarker
            key={park.id}
            center={[park.latitude as number, park.longitude as number]}
            radius={selectedParkId === park.id ? radius + 4 : radius}
            pathOptions={{
              color: selectedParkId === park.id ? "#17221a" : "#ffffff",
              weight: selectedParkId === park.id ? 3 : 2,
              fillColor: STATUS_COLORS[park.status],
              fillOpacity: 0.92,
            }}
            eventHandlers={{
              click: () => onSelectPark(park.id),
            }}
          >
            <Tooltip direction="top" offset={[0, -8]} opacity={1}>
              <strong>{park.canonical_name}</strong><br />
              {capacity || "—"} MW · {park.status.replace("_", " ")}
            </Tooltip>
            <Popup>
              <div className="map-popup">
                <span>{park.status.replace("_", " ")}</span>
                <strong>{park.canonical_name}</strong>
                <small>{park.company_name ?? "Operator unknown"}</small>
                <button type="button" onClick={() => onSelectPark(park.id)}>View evidence →</button>
              </div>
            </Popup>
          </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}
