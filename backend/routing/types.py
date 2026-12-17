from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Location:
    label: str
    lat: float
    lng: float


@dataclass
class ProviderRoute:
    """A routing alternative, normalised to miles / seconds."""
    provider_id: str
    summary: str
    distance_miles: float
    duration_seconds: float
    points: list  # [(lat, lng), ...] in travel order
    # Cumulative (miles, seconds) anchors from per-span provider data. Used to
    # estimate the elapsed time at any distance along the route.
    anchors: list = field(default_factory=list)
