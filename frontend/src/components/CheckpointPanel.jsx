import { useEffect, useRef } from "react";
import { fmtDayTime, fmtFull, fmtMiles, fmtNum, fmtTime } from "../risk";
import RiskBadge from "./RiskBadge";

const lvl = (label) => ({ Low: 1, Moderate: 2, High: 3, Severe: 4, "No Travel": 5 }[label] ?? 0);

function Detail({ cp, route }) {
  const w = cp.weather;
  return (
    <div className="cp-detail">
      <header>
        <h3>{cp.kind === "origin" ? "Origin" : cp.kind === "destination" ? "Destination" : "Checkpoint"} at mile {fmtNum(cp.distance_from_origin_miles, 1)}</h3>
        <RiskBadge level={cp.risk.overall_level} />
      </header>
      <p className="cp-eta">Estimated arrival <strong>{fmtFull(cp.estimated_arrival)}</strong> on {route.label}</p>
      {cp.weather_data_status === "unavailable" ? (
        <p className="alert-inline" role="note">
          <strong>Weather data unavailable.</strong> {cp.weather_issue} This checkpoint is not treated as safe.
        </p>
      ) : (
        <dl className="cp-weather">
          <div><dt>Wind ({w.wind_basis === "gust" ? "gusts" : "sustained"})</dt><dd>{fmtNum(w.wind_basis === "gust" ? w.gust_mph : w.wind_mph)} mph <RiskBadge level={lvl(cp.risk.wind)} /></dd></div>
          <div><dt>Rain</dt><dd>{fmtNum(w.rain_in_hr, 2)} in/hr <RiskBadge level={lvl(cp.risk.rain)} /></dd></div>
          <div><dt>Snow</dt><dd>{fmtNum(w.snow_in_hr, 2)} in/hr <RiskBadge level={lvl(cp.risk.snow)} /></dd></div>
        </dl>
      )}
      {cp.load_rule_applied && <p className="load-rule"><strong>Load rule applied.</strong> {cp.load_rule_applied}</p>}
      {w.forecast_timestamp && (
        <p className="cp-source">Forecast for {fmtDayTime(w.forecast_timestamp)} from {w.source}. This checkpoint represents miles {fmtNum(cp.represents_from_miles, 0)} to {fmtNum(cp.represents_to_miles, 0)}.</p>
      )}
    </div>
  );
}

export default function CheckpointPanel({ route, selectedId, onSelect }) {
  const rowRefs = useRef({});
  const selected = route?.checkpoints.find((c) => c.checkpoint_id === selectedId);

  useEffect(() => {
    rowRefs.current[selectedId]?.scrollIntoView({ block: "nearest" });
  }, [selectedId]);

  if (!route) {
    return (
      <section className="panel cp-panel empty" aria-labelledby="cp-h">
        <h2 id="cp-h">Checkpoints</h2>
        <p>Run a trip to see estimated arrival times and weather at each checkpoint.</p>
      </section>
    );
  }

  return (
    <section className="panel cp-panel" aria-labelledby="cp-h">
      <div className="cp-panel-grid">
        <div className="cp-current">
          <h2 id="cp-h">Checkpoints on {route.label}</h2>
          {selected ? <Detail cp={selected} route={route} /> : (
            <p className="hint">Select a checkpoint on the map or in the list to see its weather, arrival time and risk.</p>
          )}
        </div>

        <div className="cp-table-wrap">
          <table className="cp-table">
            <caption className="sr-only">Checkpoints for {route.label}, with arrival time, weather and risk</caption>
            <thead>
              <tr><th scope="col">Mile</th><th scope="col">Arrive</th><th scope="col">Wind</th><th scope="col">Rain</th><th scope="col">Snow</th><th scope="col">Risk</th></tr>
            </thead>
            <tbody>
              {route.checkpoints.map((c) => (
                <tr key={c.checkpoint_id} ref={(el) => { rowRefs.current[c.checkpoint_id] = el; }}
                  className={c.checkpoint_id === selectedId ? "sel" : ""}>
                  <th scope="row">
                    <button type="button" onClick={() => onSelect(c.checkpoint_id)} aria-current={c.checkpoint_id === selectedId}>
                      {fmtMiles(c.distance_from_origin_miles)}
                    </button>
                  </th>
                  <td>{fmtTime(c.estimated_arrival)}</td>
                  <td>{c.weather.wind_mph == null ? "n/a" : `${fmtNum(c.weather.wind_basis === "gust" ? c.weather.gust_mph : c.weather.wind_mph, 0)} mph`}</td>
                  <td>{c.weather.rain_in_hr == null ? "n/a" : fmtNum(c.weather.rain_in_hr, 2)}</td>
                  <td>{c.weather.snow_in_hr == null ? "n/a" : fmtNum(c.weather.snow_in_hr, 2)}</td>
                  <td><RiskBadge level={c.risk.overall_level} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
