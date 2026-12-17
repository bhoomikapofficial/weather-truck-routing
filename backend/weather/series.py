"""Normalised hourly forecast series (pure, no network)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54
HOUR = 3600


def mm_to_in(mm: Optional[float]) -> Optional[float]:
    return None if mm is None else round(mm / MM_PER_INCH, 4)


def cm_to_in(cm: Optional[float]) -> Optional[float]:
    return None if cm is None else round(cm / CM_PER_INCH, 4)


@dataclass(frozen=True)
class WeatherSample:
    wind_mph: Optional[float]
    gust_mph: Optional[float]
    rain_in_hr: Optional[float]
    snow_in_hr: Optional[float]
    timestamp: int  # epoch seconds of the forecast hour actually used

    @property
    def complete(self) -> bool:
        return None not in (self.wind_mph, self.rain_in_hr, self.snow_in_hr)


@dataclass
class HourlySeries:
    """Hourly values already converted to mph and inches/hour. None = missing."""
    t0: int
    wind: list
    gust: list
    rain: list
    snow: list

    def at(self, epoch: int) -> Optional[WeatherSample]:
        """Forecast for the hour nearest ``epoch``; None outside the series."""
        idx = int(math.floor((epoch - self.t0) / HOUR + 0.5))
        if idx < 0 or idx >= len(self.wind):
            return None
        return WeatherSample(self.wind[idx], self.gust[idx], self.rain[idx], self.snow[idx], self.t0 + idx * HOUR)
