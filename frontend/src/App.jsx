import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { analyzeTrip, ApiError } from "./api";
import { fmtFull } from "./risk";
import TripForm from "./components/TripForm";
import RouteComparison from "./components/RouteComparison";
import RouteMap from "./components/RouteMap";
import ForecastControls from "./components/ForecastControls";
import CheckpointPanel from "./components/CheckpointPanel";
import Notice from "./components/Notice";

const Form = memo(TripForm);
const Routes = memo(RouteComparison);
const Checkpoints = memo(CheckpointPanel);

export default function App() {
  const [status, setStatus] = useState("idle"); // idle | loading | done | error
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [lastPayload, setLastPayload] = useState(null);
  const [routeId, setRouteId] = useState(null);
  const [cpId, setCpId] = useState(null);
  const [hour, setHour] = useState(0);
  const [layer, setLayer] = useState("combined");
  const [showHeat, setShowHeat] = useState(true);
  const abortRef = useRef(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const run = useCallback(async (payload) => {
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLastPayload(payload);
    setStatus("loading");
    setError(null);
    try {
      const data = await analyzeTrip(payload, ctrl.signal);
      setResult(data);
      setRouteId(data.recommended_route_id || data.best_available_route_id || data.routes[0]?.route_id || null);
      setCpId(null);
      setHour(0);
      setStatus("done");
    } catch (err) {
      if (err.name === "AbortError") return;
      setError(err instanceof ApiError ? err : new ApiError({ message: "Something unexpected happened.", code: "unknown", retryable: true }, 0));
      setStatus("error");
    }
  }, []);

  const retry = useCallback(() => lastPayload && run(lastPayload), [lastPayload, run]);
  const selectRoute = useCallback((id) => { setRouteId(id); setCpId(null); }, []);

  const route = useMemo(() => result?.routes.find((r) => r.route_id === routeId) ?? null, [result, routeId]);
  const loading = status === "loading";

  return (
    <div className="app">
      <header className="topbar">
        <h1>Weather-Aware Truck Routing</h1>
        <p>Compare routes by weather risk, load weight and travel time.</p>
      </header>

      <div className="layout">
        <aside className="side" aria-busy={loading}>
          <Form onSubmit={run} loading={loading} serverErrors={error?.fields} />

          {loading && (
            <div className="panel loading" role="status">
              <span className="spinner" aria-hidden="true" />
              <div>
                <strong>Finding routes and checking forecasts</strong>
                <p>Long trips can take 10 to 20 seconds while we check the weather at each checkpoint.</p>
              </div>
            </div>
          )}

          {status === "error" && error && !Object.keys(error.fields).length && <Notice error={error} onRetry={retry} />}
          {status === "error" && error && Object.keys(error.fields).length > 0 && (
            <Notice error={{ ...error, retryable: false }} />
          )}

          {result && status !== "loading" && (
            <>
              <div className="trip-summary">
                <h2>{result.trip.origin} to {result.trip.destination}</h2>
                <p>Departs {fmtFull(result.trip.departure_datetime)}</p>
                <p>{Number(result.trip.load_weight_lb).toLocaleString()} lb load, weather checked every {result.trip.checkpoint_interval_miles} miles</p>
              </div>
              <Routes result={result} selectedId={routeId} onSelect={selectRoute} />
            </>
          )}
        </aside>

        <main className="main">
          <div className="map-wrap">
            <RouteMap
              result={result}
              selectedRouteId={routeId}
              onSelectRoute={selectRoute}
              selectedCheckpointId={cpId}
              onSelectCheckpoint={setCpId}
              hour={hour}
              layer={layer}
              showHeat={showHeat}
            />
            {!result && !loading && (
              <div className="map-overlay"><p><strong>Your routes will appear here.</strong> Enter a trip to compare up to three truck routes.</p></div>
            )}
            {loading && <div className="map-overlay dim" aria-hidden="true" />}
          </div>

          {result ? (
            <ForecastControls
              heatmap={result.heatmap}
              departureIso={result.trip.departure_datetime}
              hour={hour}
              onHour={setHour}
              layer={layer}
              onLayer={setLayer}
              showHeat={showHeat}
              onShowHeat={setShowHeat}
              windBasis={result.methodology.wind_basis}
            />
          ) : (
            <section className="panel forecast empty">
              <h2>Weather along the corridor</h2>
              <p>After you run a trip, a 0 to 48 hour slider shows how wind, rain and snow change along your route.</p>
            </section>
          )}

          <Checkpoints route={route} selectedId={cpId} onSelect={setCpId} />
        </main>
      </div>
    </div>
  );
}
