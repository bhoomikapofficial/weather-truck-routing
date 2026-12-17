"""Weather thresholds and load rules.

This module is the single source of truth for risk classification. It has no
Django or network dependencies so every boundary can be unit tested.

Boundary convention (the brief's table has overlapping endpoints such as 25 mph
and 0.25 in/hr, so we make it non-overlapping):

* Every band is lower-inclusive and upper-exclusive: 25.0 mph is Moderate,
  24.99 is Low; 0.25 in/hr rain is High.
* Rain and snow use "strictly greater than" for No Travel, exactly as the brief
  states (> 1.00 in/hr rain, > 3.0 in/hr snow), so 1.00 in/hr is still Severe.
* Wind uses ">= 55 mph" for No Travel, as the brief states.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional


class Risk(IntEnum):
    LOW = 1
    MODERATE = 2
    HIGH = 3
    SEVERE = 4
    NO_TRAVEL = 5

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    Risk.LOW: "Low",
    Risk.MODERATE: "Moderate",
    Risk.HIGH: "High",
    Risk.SEVERE: "Severe",
    Risk.NO_TRAVEL: "No Travel",
}

# Numeric weights used only for the distance-weighted "average risk".
# The brief does not define them; ordinal 1-5 is the documented choice.
RISK_SCORE = {risk: int(risk) for risk in Risk}

# (lower bound inclusive, resulting level) checked from most to least severe.
_WIND_BANDS = (
    (55.0, Risk.NO_TRAVEL),
    (45.0, Risk.SEVERE),
    (35.0, Risk.HIGH),
    (25.0, Risk.MODERATE),
)


def _valid(value: Optional[float]) -> bool:
    return value is not None and not (isinstance(value, float) and math.isnan(value))


def classify_wind(mph: float) -> Risk:
    for lower, level in _WIND_BANDS:
        if mph >= lower:
            return level
    return Risk.LOW


def _classify_rate(value: float, moderate: float, high: float, severe: float, no_travel_above: float) -> Risk:
    if value > no_travel_above:
        return Risk.NO_TRAVEL
    if value >= severe:
        return Risk.SEVERE
    if value >= high:
        return Risk.HIGH
    if value >= moderate:
        return Risk.MODERATE
    return Risk.LOW


def classify_rain(inches_per_hour: float) -> Risk:
    return _classify_rate(inches_per_hour, 0.10, 0.25, 0.50, 1.00)


def classify_snow(inches_per_hour: float) -> Risk:
    return _classify_rate(inches_per_hour, 0.5, 1.0, 2.0, 3.0)


@dataclass(frozen=True)
class LoadRule:
    rule_id: str
    wind_min_mph: float  # inclusive
    wind_max_mph: float  # exclusive
    load_over_lb: float  # load must be strictly greater than this
    result: Risk
    description: str


LOAD_RULES = (
    LoadRule(
        "wind_45_54_load_over_30000",
        45.0, 55.0, 30_000, Risk.NO_TRAVEL,
        "Wind 45\u201354 mph with a load over 30,000 lb is No Travel.",
    ),
    LoadRule(
        "wind_35_44_load_over_40000",
        35.0, 45.0, 40_000, Risk.SEVERE,
        "Wind 35\u201344 mph with a load over 40,000 lb is Severe.",
    ),
)


def apply_load_rules(wind_mph: float, base: Risk, load_lb: float) -> tuple[Risk, Optional[LoadRule]]:
    """Apply load rules after base classification. Never lowers the risk; if
    several rules match, the most restrictive result wins."""
    risk, applied = base, None
    for rule in LOAD_RULES:
        if rule.wind_min_mph <= wind_mph < rule.wind_max_mph and load_lb > rule.load_over_lb:
            if rule.result > risk:
                risk, applied = rule.result, rule
    return risk, applied


@dataclass(frozen=True)
class Assessment:
    wind: Optional[Risk]
    rain: Optional[Risk]
    snow: Optional[Risk]
    overall: Optional[Risk]  # None when any measurement is unavailable
    load_rule: Optional[LoadRule]


def assess(wind_mph: Optional[float], rain_in_hr: Optional[float], snow_in_hr: Optional[float], load_lb: float) -> Assessment:
    """Classify one point in space/time.

    A missing measurement yields ``None`` for that condition and for ``overall``;
    it is never treated as Low.
    """
    wind = rain = snow = None
    rule = None
    if _valid(wind_mph):
        wind, rule = apply_load_rules(wind_mph, classify_wind(wind_mph), load_lb)
    if _valid(rain_in_hr):
        rain = classify_rain(rain_in_hr)
    if _valid(snow_in_hr):
        snow = classify_snow(snow_in_hr)
    parts = (wind, rain, snow)
    overall = None if any(p is None for p in parts) else max(parts)
    return Assessment(wind, rain, snow, overall, rule)
