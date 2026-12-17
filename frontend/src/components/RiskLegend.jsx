import { LEVELS, RISK } from "../risk";

export default function RiskLegend({ includeUnavailable = true }) {
  const levels = includeUnavailable ? [...LEVELS, 0] : LEVELS;
  return (
    <ul className="legend" aria-label="Risk legend">
      {levels.map((l) => (
        <li key={l}>
          <span className={`legend-swatch ${l === 0 ? "hatch" : ""}`} style={{ "--risk": RISK[l].color, "--ink": RISK[l].ink }} aria-hidden="true">
            {RISK[l].short}
          </span>
          {RISK[l].label}
        </li>
      ))}
    </ul>
  );
}
