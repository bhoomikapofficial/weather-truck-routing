"""Deterministic route ranking.

Lexicographic order: severe miles -> high miles -> average risk -> travel time.
Ties on every criterion fall back to the provider's own order so the same
input always produces the same ranking.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Sequence


@dataclass(frozen=True)
class RouteScore:
    route_id: str
    label: str
    order: int
    has_no_travel: bool
    severe_miles: float
    high_miles: float
    average_risk_score: Optional[float]
    duration_minutes: float


@dataclass
class RankingResult:
    ordered_ids: list[str]
    recommended_id: Optional[str]
    best_available_id: Optional[str]
    status: str  # "recommended" | "no_safe_route"
    reason: str
    excluded_ids: list[str] = field(default_factory=list)


def _key(s: RouteScore):
    avg = 99.0 if s.average_risk_score is None else s.average_risk_score
    # Rounding removes float noise so genuine ties fall through to the next rule.
    return (round(s.severe_miles, 1), round(s.high_miles, 1), round(avg, 2), round(s.duration_minutes, 1), s.order)


def _fmt_duration(minutes: float) -> str:
    m = int(round(minutes))
    return f"{m // 60}h {m % 60:02d}m"


def _reason(winner: RouteScore, runner: Optional[RouteScore]) -> str:
    if runner is None:
        return "Only route available."
    w, r = _key(winner), _key(runner)
    if w[0] != r[0]:
        return f"Fewest severe miles: {winner.severe_miles:.1f} vs {runner.severe_miles:.1f} on {runner.label}."
    if w[1] != r[1]:
        return (f"Tied on severe miles; fewest high-risk miles: "
                f"{winner.high_miles:.1f} vs {runner.high_miles:.1f} on {runner.label}.")
    if w[2] != r[2]:
        a = winner.average_risk_score if winner.average_risk_score is not None else float("nan")
        b = runner.average_risk_score if runner.average_risk_score is not None else float("nan")
        return f"Tied on severe and high-risk miles; lowest average risk: {a:.2f} vs {b:.2f} on {runner.label}."
    if w[3] != r[3]:
        return (f"Same weather exposure; shortest travel time: "
                f"{_fmt_duration(winner.duration_minutes)} vs {_fmt_duration(runner.duration_minutes)} on {runner.label}.")
    return f"Tied with {runner.label} on every criterion; kept the routing provider's first choice."


def rank_routes(scores: Sequence[RouteScore], exclude_no_travel: bool = True) -> RankingResult:
    if not scores:
        return RankingResult([], None, None, "no_safe_route", "No routes available.")

    ranked = sorted(scores, key=_key)
    safe = [s for s in ranked if not s.has_no_travel]
    flagged = [s for s in ranked if s.has_no_travel]

    if exclude_no_travel and safe:
        eligible, excluded = safe, flagged
        ordered = safe + flagged
    elif exclude_no_travel and not safe:
        # Every route has a No Travel checkpoint: nothing is "safe".
        return RankingResult(
            ordered_ids=[s.route_id for s in ranked],
            recommended_id=None,
            best_available_id=ranked[0].route_id,
            status="no_safe_route",
            reason=("Every route contains a No Travel checkpoint for this load and departure time. "
                    f"{ranked[0].label} has the least exposure, but no route is considered safe."),
            excluded_ids=[s.route_id for s in ranked],
        )
    else:
        eligible, excluded, ordered = ranked, [], ranked

    reason = _reason(eligible[0], eligible[1] if len(eligible) > 1 else None)
    if excluded:
        reason = ("Routes with a No Travel checkpoint were excluded. "
                  + ("Only route without one." if len(eligible) == 1 else reason))
    return RankingResult(
        ordered_ids=[s.route_id for s in ordered],
        recommended_id=eligible[0].route_id,
        best_available_id=eligible[0].route_id,
        status="recommended",
        reason=reason,
        excluded_ids=[s.route_id for s in excluded],
    )
