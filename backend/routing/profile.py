"""Position and elapsed-time lookup along a route, plus checkpoint placement."""
from __future__ import annotations

from .geometry import cumulative_miles, interpolate
from .types import ProviderRoute

# Don't place an interval checkpoint closer than this to the destination one.
MIN_GAP_MILES = 0.5


class RouteProfile:
    def __init__(self, route: ProviderRoute):
        self.total_miles = float(route.distance_miles)
        self.total_seconds = float(route.duration_seconds)
        self.points = route.points

        raw = cumulative_miles(route.points)
        scale = self.total_miles / raw[-1] if raw[-1] > 0 else 0.0
        # Rescale haversine distances so they agree with the provider's length.
        self.cum_miles = [d * scale for d in raw]

        anchors = route.anchors or [(0.0, 0.0), (self.total_miles, self.total_seconds)]
        a_miles = [a[0] for a in anchors]
        a_secs = [a[1] for a in anchors]
        if a_miles[0] > 0:
            a_miles.insert(0, 0.0)
            a_secs.insert(0, 0.0)
        m_scale = self.total_miles / a_miles[-1] if a_miles[-1] > 0 else 1.0
        s_scale = self.total_seconds / a_secs[-1] if a_secs[-1] > 0 else 1.0
        self.anchor_miles = [m * m_scale for m in a_miles]
        self.anchor_seconds = [s * s_scale for s in a_secs]

    def position_at(self, miles: float) -> tuple[float, float]:
        miles = min(max(miles, 0.0), self.total_miles)
        lat = interpolate(self.cum_miles, [p[0] for p in self.points], miles)
        lng = interpolate(self.cum_miles, [p[1] for p in self.points], miles)
        return lat, lng

    def seconds_at(self, miles: float) -> float:
        return interpolate(self.anchor_miles, self.anchor_seconds, min(max(miles, 0.0), self.total_miles))


def checkpoint_distances(total_miles: float, interval_miles: float) -> list[float]:
    """Origin, every ``interval`` miles along the route, then the destination."""
    if total_miles <= 0:
        return [0.0]
    distances = [0.0]
    k = 1
    while k * interval_miles < total_miles - MIN_GAP_MILES:
        distances.append(float(k * interval_miles))
        k += 1
    distances.append(float(total_miles))
    return distances
