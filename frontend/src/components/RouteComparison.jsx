import { ROUTE_COLORS, RISK, fmtDayTime, fmtDuration, fmtMiles, fmtNum, riskFromScore } from "../risk";
import RiskBadge from "./RiskBadge";
import RouteStrip from "./RouteStrip";

function RouteCard({ route, index, selected, onSelect, bestAvailable, noSafe }) {
  const color = ROUTE_COLORS[(Number(route.route_id.split("_")[1]) - 1) % ROUTE_COLORS.length];
  const avgLevel = riskFromScore(route.average_risk_score);
  let flag = null;
  if (route.is_recommended) flag = <span className="flag flag-rec">Recommended</span>;
  else if (noSafe && bestAvailable) flag = <span className="flag flag-warn">Least exposure, not safe</span>;
  return (
    <article className={`route-card ${selected ? "selected" : ""} ${route.is_recommended ? "recommended" : ""}`} style={{ "--route": color }}>
      <button type="button" className="route-card-btn" aria-pressed={selected} onClick={() => onSelect(route.route_id)}>
        <header>
          <span className="route-name"><span className="route-swatch" aria-hidden="true" />{route.label}</span>
          {flag}
        </header>
        <p className="route-summary">{route.summary}</p>

        <RouteStrip route={route} />

        {route.has_no_travel && (
          <p className="alert-inline" role="note">
            <strong>No Travel conditions</strong> at {route.no_travel_checkpoints} checkpoint{route.no_travel_checkpoints === 1 ? "" : "s"} for this load.
          </p>
        )}

        <dl className="metrics">
          <div><dt>Distance</dt><dd>{fmtMiles(route.distance_miles)}</dd></div>
          <div><dt>Drive time</dt><dd>{fmtDuration(route.duration_minutes)}</dd></div>
          <div><dt>Arrive</dt><dd>{fmtDayTime(route.estimated_arrival)}</dd></div>
          <div><dt>Severe miles</dt><dd className={route.severe_miles > 0 ? "bad" : ""}>{fmtMiles(route.severe_miles)}</dd></div>
          <div><dt>High-risk miles</dt><dd>{fmtMiles(route.high_miles)}</dd></div>
          <div>
            <dt>Average risk</dt>
            <dd>{route.average_risk_score == null ? "n/a" : <><RiskBadge level={avgLevel} compact /> {fmtNum(route.average_risk_score, 2)}</>}</dd>
          </div>
        </dl>

        {route.unavailable_checkpoints > 0 && (
          <p className="gap-note">
            No forecast at {route.unavailable_checkpoints} of {route.checkpoint_count} checkpoints ({fmtMiles(route.unavailable_miles)}). These miles are not counted as safe.
          </p>
        )}
        <p className="sr-only">Rank {index + 1} of the available routes.</p>
      </button>
    </article>
  );
}

export default function RouteComparison({ result, selectedId, onSelect }) {
  const noSafe = result.recommendation_status === "no_safe_route";
  return (
    <section aria-labelledby="routes-h" className="routes">
      <h2 id="routes-h" className="sr-only">Route options</h2>

      <div className={`banner ${noSafe ? "banner-warn" : "banner-ok"}`} role="status">
        {noSafe ? (
          <>
            <strong>No route is considered safe</strong>
            <p>{result.recommendation_reason}</p>
          </>
        ) : (
          <>
            <strong>
              Recommended: {result.routes.find((r) => r.is_recommended)?.label}{" "}
              <span className="banner-via">{result.routes.find((r) => r.is_recommended)?.summary}</span>
            </strong>
            <p>{result.recommendation_reason}</p>
          </>
        )}
      </div>

      {result.warnings.length > 0 && (
        <ul className="warnings">
          {result.warnings.map((w) => <li key={w}>{w}</li>)}
        </ul>
      )}

      <p className="count-note">
        {result.routes_returned} of 3 route alternatives available. Routes are ranked by severe miles, then high-risk miles, then average risk, then travel time.
      </p>

      <div className="cards">
        {result.routes.map((r, i) => (
          <RouteCard key={r.route_id} route={r} index={i} selected={r.route_id === selectedId} onSelect={onSelect}
            noSafe={noSafe} bestAvailable={r.route_id === result.best_available_route_id} />
        ))}
      </div>
    </section>
  );
}
