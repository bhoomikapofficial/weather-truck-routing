import { RISK } from "../risk";

// Colour is never the only signal: every badge carries a letter and the full label.
export default function RiskBadge({ level, compact = false }) {
  const r = RISK[level] ?? RISK[0];
  return (
    <span className={`badge ${level === 0 ? "badge-unavailable" : ""}`} style={{ "--risk": r.color, "--ink": r.ink }}>
      <span className="badge-glyph" aria-hidden="true">{r.short}</span>
      {compact ? <span className="sr-only">{r.label}</span> : <span>{r.label}</span>}
    </span>
  );
}
