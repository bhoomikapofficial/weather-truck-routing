import { useMemo } from "react";
import { RISK } from "../risk";

/**
 * A strip map of the whole trip: each stretch of road is coloured by the risk
 * of the checkpoint that represents it, so you can see *where* the bad weather is.
 */
export default function RouteStrip({ route }) {
  const { runs, summary } = useMemo(() => {
    const runs = [];
    for (const c of route.checkpoints) {
      const miles = c.represents_to_miles - c.represents_from_miles;
      if (miles <= 0) continue;
      const level = c.risk.overall_level;
      const last = runs[runs.length - 1];
      if (last && last.level === level) last.miles += miles;
      else runs.push({ level, miles });
    }
    const worst = Math.max(0, ...runs.map((r) => r.level));
    const gaps = runs.filter((r) => r.level === 0).length;
    return {
      runs,
      summary: `Weather along the route. Worst conditions: ${RISK[worst].label}.${gaps ? " Some stretches have no forecast data." : ""}`,
    };
  }, [route]);

  return (
    <div className="strip" role="img" aria-label={summary}>
      {runs.map((r, i) => (
        <span
          key={i}
          className={`strip-run ${r.level === 0 ? "hatch" : ""}`}
          style={{ flexGrow: r.miles, "--risk": RISK[r.level].color }}
          title={`${RISK[r.level].label}: ${r.miles.toFixed(0)} mi`}
        />
      ))}
    </div>
  );
}
