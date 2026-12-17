import { Fragment, memo, useEffect, useMemo } from "react";
import L from "leaflet";
import { MapContainer, Marker, Polyline, TileLayer, Tooltip, useMap } from "react-leaflet";
import HeatLayer from "./HeatLayer";
import { ROUTE_COLORS, RISK, fmtDayTime, fmtMiles } from "../risk";

const iconCache = new Map();
function checkpointIcon(level, selected) {
  const key = `${level}-${selected}`;
  if (!iconCache.has(key)) {
    const r = RISK[level] ?? RISK[0];
    const size = selected ? 30 : 22;
    iconCache.set(key, L.divIcon({
      className: "cp-icon",
      html: `<span class="cp ${selected ? "cp-selected" : ""} ${level === 0 ? "cp-unavailable" : ""}" style="--risk:${r.color};--ink:${r.ink}">${r.short}</span>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    }));
  }
  return iconCache.get(key);
}

const endpointIcon = (letter) =>
  L.divIcon({ className: "cp-icon", html: `<span class="endpoint">${letter}</span>`, iconSize: [30, 30], iconAnchor: [15, 15] });
const ORIGIN_ICON = endpointIcon("A");
const DEST_ICON = endpointIcon("B");

function FitBounds({ bounds, token }) {
  const map = useMap();
  useEffect(() => {
    if (bounds) map.fitBounds(bounds, { padding: [48, 48] });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);
  return null;
}

// Only reacts to a *new selection*, never to re-renders, so moving the forecast
// slider can't yank the map back after the user has panned elsewhere.
function Reveal({ id, position }) {
  const map = useMap();
  useEffect(() => {
    if (position && !map.getBounds().pad(-0.1).contains(position)) map.panTo(position);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, id]);
  return null;
}

const Checkpoints = memo(function Checkpoints({ checkpoints, selectedId, onSelect }) {
  return checkpoints.map((c) => {
    const selected = c.checkpoint_id === selectedId;
    return (
      <Marker
        key={c.checkpoint_id}
        position={[c.latitude, c.longitude]}
        icon={checkpointIcon(c.risk.overall_level, selected)}
        zIndexOffset={selected ? 1000 : c.risk.overall_level * 10}
        eventHandlers={{ click: () => onSelect(c.checkpoint_id) }}
        title={`Mile ${c.distance_from_origin_miles}: ${c.risk.overall}`}
        alt={`Checkpoint at mile ${c.distance_from_origin_miles}, ${c.risk.overall} risk`}
      >
        <Tooltip direction="top" offset={[0, -10]}>
          <strong>{fmtMiles(c.distance_from_origin_miles)}</strong> from start: {c.risk.overall}
          <br />Arrive {fmtDayTime(c.estimated_arrival)}
        </Tooltip>
      </Marker>
    );
  });
});

const RouteLines = memo(function RouteLines({ routes, selectedId, onSelect }) {
  const ordered = [...routes].sort((a, b) => (a.route_id === selectedId) - (b.route_id === selectedId));
  return ordered.map((r) => {
    const color = ROUTE_COLORS[(Number(r.route_id.split("_")[1]) - 1) % ROUTE_COLORS.length];
    const selected = r.route_id === selectedId;
    return (
      <Fragment key={r.route_id}>
        {selected && <Polyline positions={r.geometry} pathOptions={{ color: "#fff", weight: 11, opacity: 0.95, interactive: false }} />}
        <Polyline
          positions={r.geometry}
          pathOptions={{ color, weight: selected ? 6 : 4, opacity: selected ? 1 : 0.7, dashArray: r.is_recommended || selected ? undefined : "2 8", lineCap: "round" }}
          eventHandlers={{ click: () => onSelect(r.route_id) }}
        >
          <Tooltip sticky>{r.label}{r.is_recommended ? " (recommended)" : ""}: {r.summary}</Tooltip>
        </Polyline>
      </Fragment>
    );
  });
});

export default function RouteMap({ result, selectedRouteId, onSelectRoute, selectedCheckpointId, onSelectCheckpoint, hour, layer, showHeat }) {
  const selectedRoute = result?.routes.find((r) => r.route_id === selectedRouteId);
  const bounds = useMemo(() => {
    if (!result) return null;
    const pts = result.routes.flatMap((r) => r.geometry);
    return pts.length ? L.latLngBounds(pts) : null;
  }, [result]);
  const selectedCp = selectedRoute?.checkpoints.find((c) => c.checkpoint_id === selectedCheckpointId);

  return (
    <MapContainer center={[39.5, -98.35]} zoom={4} className="map" preferCanvas zoomControl scrollWheelZoom>
      <TileLayer
        url={`https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png?key=${import.meta.env.VITE_CARTO_API_KEY}`}
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
        subdomains="abcd"
        maxZoom={19}
      />
      {result && (
        <>
          <FitBounds bounds={bounds} token={result.trip.departure_datetime + result.trip.origin + result.trip.destination + result.routes.length} />
          <HeatLayer points={result.heatmap.points} hour={hour} layer={layer} radiusMiles={result.heatmap.radius_miles} visible={showHeat && result.heatmap.available} />
          <RouteLines routes={result.routes} selectedId={selectedRouteId} onSelect={onSelectRoute} />
          <Marker position={[result.trip.origin_location.latitude, result.trip.origin_location.longitude]} icon={ORIGIN_ICON} zIndexOffset={2000} title={`Origin: ${result.trip.origin}`}>
            <Tooltip direction="top" offset={[0, -12]}>Origin: {result.trip.origin}</Tooltip>
          </Marker>
          <Marker position={[result.trip.destination_location.latitude, result.trip.destination_location.longitude]} icon={DEST_ICON} zIndexOffset={2000} title={`Destination: ${result.trip.destination}`}>
            <Tooltip direction="top" offset={[0, -12]}>Destination: {result.trip.destination}</Tooltip>
          </Marker>
          {selectedRoute && (
            <Checkpoints checkpoints={selectedRoute.checkpoints} selectedId={selectedCheckpointId} onSelect={onSelectCheckpoint} />
          )}
          <Reveal id={selectedCheckpointId} position={selectedCp ? [selectedCp.latitude, selectedCp.longitude] : null} />
        </>
      )}
    </MapContainer>
  );
}
