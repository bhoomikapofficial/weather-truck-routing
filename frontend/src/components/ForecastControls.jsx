import { useMemo } from "react";
import { LAYERS, RISK, addHours, fmtFull } from "../risk";
import RiskLegend from "./RiskLegend";

export default function ForecastControls({ heatmap, departureIso, hour, onHour, layer, onLayer, showHeat, onShowHeat, windBasis }) {
  const selectedTime = addHours(departureIso, hour);
  const layerInfo = LAYERS.find((l) => l.id === layer);

  const coverage = useMemo(() => {
    const pts = heatmap.points;
    if (!pts.length) return { available: 0, total: 0, worst: 0 };
    let available = 0;
    let worst = 0;
    for (const p of pts) {
      const lvl = p.levels[layer]?.[hour] ?? 0;
      if (lvl > 0) available += 1;
      if (lvl > worst) worst = lvl;
    }
    return { available, total: pts.length, worst };
  }, [heatmap, hour, layer]);

  const noData = coverage.available === 0;

  return (
    <section className="panel forecast" aria-labelledby="forecast-h">
      <div className="forecast-top">
        <div>
          <h2 id="forecast-h">Weather along the corridor</h2>
          <p className="forecast-time" aria-live="polite">
            <strong>+{hour} h</strong>
            <span>{fmtFull(selectedTime)}</span>
          </p>
        </div>
        <label className="toggle">
          <input type="checkbox" checked={showHeat} onChange={(e) => onShowHeat(e.target.checked)} />
          Show heatmap
        </label>
      </div>

      <div className="slider">
        <input
          type="range" min="0" max="48" step="1" value={hour}
          onChange={(e) => onHour(Number(e.target.value))}
          aria-label="Forecast time, hours after departure"
          aria-valuetext={`${hour} hours after departure, ${fmtFull(selectedTime)}`}
        />
        <div className="slider-ticks" aria-hidden="true">
          {[0, 12, 24, 36, 48].map((t) => <span key={t}>{t === 0 ? "Departure" : `+${t} h`}</span>)}
        </div>
      </div>

      <div className="forecast-bottom">
        <div className="segmented" role="radiogroup" aria-label="Heatmap layer">
          {LAYERS.map((l) => (
            <label key={l.id} className={layer === l.id ? "on" : ""} title={l.hint}>
              <input type="radio" name="layer" value={l.id} checked={layer === l.id} onChange={() => onLayer(l.id)} />
              {l.label}
            </label>
          ))}
        </div>
        <RiskLegend />
      </div>

      <p className={`forecast-note ${noData ? "warn" : ""}`}>
        {!heatmap.available
          ? "No forecast data is available for this corridor, so nothing is shown. That does not mean conditions are safe."
          : noData
          ? "No forecast data is available for this time. That does not mean conditions are safe."
          : `${layerInfo.hint}. Worst level at this time: ${RISK[coverage.worst].label}.${
              coverage.available < coverage.total ? ` ${coverage.total - coverage.available} of ${coverage.total} sample points have no data (grey).` : ""
            }${layer === "wind" || layer === "combined" ? ` Wind basis: ${windBasis === "gust" ? "gusts" : "sustained speed"}.` : ""}`}
      </p>
    </section>
  );
}
