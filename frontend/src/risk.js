// Single place for risk presentation so map, cards and tables always agree.
// Level 0 means "no forecast data" and is never styled as safe.
export const RISK = {
  0: { label: "Unavailable", short: "?", color: "#5f6b75", ink: "#fff", heat: "95,107,117", alpha: 0.3 },
  1: { label: "Low", short: "L", color: "#23864a", ink: "#fff", heat: "35,134,74", alpha: 0.2 },
  2: { label: "Moderate", short: "M", color: "#e6b422", ink: "#1b1f23", heat: "230,180,34", alpha: 0.4 },
  3: { label: "High", short: "H", color: "#ee7f22", ink: "#1b1f23", heat: "238,127,34", alpha: 0.5 },
  4: { label: "Severe", short: "S", color: "#d1363a", ink: "#fff", heat: "209,54,58", alpha: 0.6 },
  5: { label: "No Travel", short: "N", color: "#5b1d78", ink: "#fff", heat: "91,29,120", alpha: 0.7 },
};

export const LEVELS = [1, 2, 3, 4, 5];
export const ROUTE_COLORS = ["#1560d4", "#7d4cdb", "#33414d"];

export const LAYERS = [
  { id: "combined", label: "Combined risk", hint: "Worst of wind, rain and snow, including load rules" },
  { id: "wind", label: "Wind", hint: "Wind speed, including the load-weight rules" },
  { id: "rain", label: "Rain", hint: "Rainfall rate" },
  { id: "snow", label: "Snow", hint: "Snowfall rate" },
];

export const riskFromScore = (score) =>
  score == null ? 0 : Math.min(5, Math.max(1, Math.round(score)));

const timeFmt = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });
const dayTimeFmt = new Intl.DateTimeFormat(undefined, {
  weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
});
const fullFmt = new Intl.DateTimeFormat(undefined, {
  weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short",
});

export const fmtTime = (iso) => timeFmt.format(new Date(iso));
export const fmtDayTime = (iso) => dayTimeFmt.format(new Date(iso));
export const fmtFull = (iso) => fullFmt.format(new Date(iso));

export function fmtDuration(minutes) {
  const m = Math.round(minutes);
  const h = Math.floor(m / 60);
  return h ? `${h}h ${String(m % 60).padStart(2, "0")}m` : `${m}m`;
}

export const fmtMiles = (v) => (v == null ? "n/a" : `${Number(v).toFixed(v >= 100 ? 0 : 1)} mi`);
export const fmtNum = (v, digits = 1) => (v == null ? "n/a" : Number(v).toFixed(digits));

export const addHours = (iso, hours) => new Date(new Date(iso).getTime() + hours * 3600_000).toISOString();
