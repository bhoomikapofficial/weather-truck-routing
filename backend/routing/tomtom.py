
"""TomTom geocoding + truck routing client."""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import quote

import requests

from common.errors import (
    LocationNotFound,
    NoRoutesFound,
    RoutingProviderError,
)
from .geometry import METERS_PER_MILE
from .types import Location, ProviderRoute

log = logging.getLogger(__name__)

GEOCODE_URL = "https://api.tomtom.com/search/2/geocode"
ROUTING_URL = "https://api.tomtom.com/routing/1/calculateRoute"
TIMEOUT = (5, 25)


def parse_routes(payload: dict) -> list[ProviderRoute]:
    """Convert TomTom route responses into our common route structure."""
    routes = []

    for idx, raw in enumerate(payload.get("routes", []), start=1):
        legs = raw.get("legs") or []
        points = []

        for leg in legs:
            for point in leg.get("points", []):
                lat = point.get("latitude")
                lng = point.get("longitude")

                if lat is not None and lng is not None:
                    coordinate = (float(lat), float(lng))

                    if not points or points[-1] != coordinate:
                        points.append(coordinate)

        summary = raw.get("summary") or {}

        length_m = float(summary.get("lengthInMeters") or 0)
        duration_s = float(summary.get("travelTimeInSeconds") or 0)

        if not length_m or not duration_s:
            length_m = sum(
                float((leg.get("summary") or {}).get("lengthInMeters") or 0)
                for leg in legs
            )
            duration_s = sum(
                float((leg.get("summary") or {}).get("travelTimeInSeconds") or 0)
                for leg in legs
            )

        if len(points) < 2 or length_m <= 0 or duration_s <= 0:
            continue

        routes.append(
            ProviderRoute(
                provider_id=f"tomtom_{idx}",
                summary=f"TomTom Route {idx}",
                distance_miles=length_m / METERS_PER_MILE,
                duration_seconds=duration_s,
                points=points,
                anchors=[],
            )
        )

    return routes


class TomTomClient:
    def __init__(
        self,
        api_key: str,
        session: Optional[requests.Session] = None,
        countries: str = "",
    ):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.countries = countries

    def _get(self, url: str, params: dict, error_cls):
        if not self.api_key:
            raise error_cls(
                "TOMTOM_API_KEY is not configured on the server.",
                retryable=False,
            )

        try:
            response = self.session.get(
                url,
                params={**params, "key": self.api_key},
                timeout=TIMEOUT,
            )
        except requests.Timeout:
            raise error_cls(
                "TomTom request timed out. Please try again."
            )
        except requests.RequestException:
            raise error_cls(
                "Could not reach TomTom. Please try again."
            )

        if response.status_code == 429:
            raise error_cls(
                "TomTom rate limit reached. Please wait and retry."
            )

        if response.status_code in (401, 403):
            raise error_cls(
                "TomTom rejected the API key or API product access.",
                retryable=False,
            )

        if response.status_code >= 400:
            try:
                detail = response.json().get("errorText", "")
            except ValueError:
                detail = ""

            log.warning(
                "TomTom error %s: %s",
                response.status_code,
                detail,
            )

            raise error_cls(
                f"TomTom returned an error ({response.status_code}). "
                f"{detail}".strip(),
                retryable=response.status_code >= 500,
            )

        try:
            return response.json()
        except ValueError:
            raise error_cls(
                "TomTom returned an unreadable response."
            )

    def search(self, query: str, limit: int = 5) -> list[Location]:
        url = f"{GEOCODE_URL}/{quote(query, safe='')}.json"

        data = self._get(
            url,
            {"limit": limit},
            RoutingProviderError,
        )

        results = []

        for item in data.get("results", []):
            position = item.get("position") or {}

            if "lat" not in position or "lon" not in position:
                continue

            address = item.get("address") or {}
            label = (
                address.get("freeformAddress")
                or item.get("poi", {}).get("name")
                or query
            )

            results.append(
                Location(
                    label,
                    float(position["lat"]),
                    float(position["lon"]),
                )
            )

        return results

    def geocode(self, query: str, field: str) -> Location:
        found = self.search(query, limit=1)

        if not found:
            raise LocationNotFound(
                f"We couldn't find “{query}”. "
                "Try a city, state or full address.",
                field=field,
            )

        return found[0]

    def routes(
        self,
        origin: Location,
        destination: Location,
        alternatives: int = 2,
    ) -> list[ProviderRoute]:

        coordinates = (
            f"{origin.lat},{origin.lng}:"
            f"{destination.lat},{destination.lng}"
        )

        url = f"{ROUTING_URL}/{coordinates}/json"

        params = {
            "travelMode": "truck",
            "routeType": "fastest",
            "maxAlternatives": min(max(alternatives, 0), 5),
            "routeRepresentation": "polyline",
            "computeTravelTimeFor": "all",
            "traffic": "false",
        }

        data = self._get(
            url,
            params,
            RoutingProviderError,
        )

        routes = parse_routes(data)

        if not routes:
            raise NoRoutesFound(
                "No truck route was found between these locations."
            )

        return routes
