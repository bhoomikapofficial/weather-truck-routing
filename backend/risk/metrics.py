"""Route-level metrics from checkpoint risks.

Allocation method (documented in the README):
each checkpoint "represents" the stretch of road from the midpoint between it
and the previous checkpoint to the midpoint between it and the next one. The
first checkpoint (origin) starts at 0 and the last (destination) ends at the
route's total length, so the partial final segment is handled naturally and the
represented miles always sum to the route distance.
"""
from __future__ import annotations

from typing import Optional, Sequence

from .rules import RISK_SCORE, Risk


def segment_bounds(distances: Sequence[float], total_miles: float) -> list[tuple[float, float]]:
    n = len(distances)
    bounds = []
    for i, d in enumerate(distances):
        lo = 0.0 if i == 0 else (distances[i - 1] + d) / 2.0
        hi = total_miles if i == n - 1 else (d + distances[i + 1]) / 2.0
        bounds.append((max(0.0, lo), min(total_miles, max(hi, lo))))
    return bounds


def compute_route_metrics(
    distances: Sequence[float], risks: Sequence[Optional[Risk]], total_miles: float
) -> dict:
    """``risks[i]`` is the overall risk of checkpoint i, or None if unavailable."""
    bounds = segment_bounds(distances, total_miles)
    miles_by_risk = {risk.label: 0.0 for risk in Risk}
    unavailable = 0.0
    weighted = 0.0
    scored_miles = 0.0
    for (lo, hi), risk in zip(bounds, risks):
        miles = hi - lo
        if risk is None:
            unavailable += miles
            continue
        miles_by_risk[risk.label] += miles
        weighted += RISK_SCORE[risk] * miles
        scored_miles += miles
    avg = weighted / scored_miles if scored_miles > 0 else None
    return {
        "miles_by_risk": {k: round(v, 2) for k, v in miles_by_risk.items()},
        "unavailable_miles": round(unavailable, 2),
        # "Severe miles" for ranking means Severe *or worse*: No Travel miles are
        # at least as dangerous and must never make a route look better.
        "severe_miles": round(miles_by_risk["Severe"] + miles_by_risk["No Travel"], 2),
        "high_miles": round(miles_by_risk["High"], 2),
        "no_travel_miles": round(miles_by_risk["No Travel"], 2),
        "average_risk_score": None if avg is None else round(avg, 3),
        "has_no_travel": any(r == Risk.NO_TRAVEL for r in risks),
    }
