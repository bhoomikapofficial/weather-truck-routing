"""HERE geocoding + Routing v8 (truck mode) client.

Everything provider-specific lives here so the risk engine never sees raw HERE
payloads. ``parse_routes`` is a pure function and is unit tested.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Optional

import requests

from common.errors import LocationNotFound, NoRoutesFound, RoutingProviderError
from . import flexpolyline
from .geometry import METERS_PER_MILE
from .types import Location, ProviderRoute

log = logging.getLogger(__name__)

GEOCODE_URL = "https://geocode.search.hereapi.com/v1/geocode"
ROUTING_URL = "https://router.hereapi.com/v8/routes"
TIMEOUT = (5, 25)


def _first_value(items) -> Optional[str]:
    if items:
        value = items[0].get("value")
        return value or None
    return None


def _summarise(spans: list, fallback: str) -> str:
    """'via I-35E and I-45' from the road numbers/names that cover the most distance."""
    by_number, by_name = defaultdict(float), defaultdict(float)
    for span in spans:
        length = span.get("length", 0) or 0
        number = _first_value(span.get("routeNumbers"))
        name = _first_value(span.get("names"))
        if number:
            by_number[number] += length
        elif name:
            by_name[name] += length
    source = by_number or by_name
    if not source:
        return fallback
    top = [k for k, _ in sorted(source.items(), key=lambda kv: -kv[1])[:3]]
    return "via " + (top[0] if len(top) == 1 else ", ".join(top[:-1]) + " and " + top[-1])


def parse_routes(payload: dict) -> list[ProviderRoute]:
    routes = []
    for idx, raw in enumerate(payload.get("routes", []), start=1):
        points, anchors, spans_all = [], [(0.0, 0.0)], []
        length_m = duration_s = 0.0
        cum_m = cum_s = 0.0
        for section in raw.get("sections", []):
            poly = section.get("polyline")
            if not poly:
                continue
            decoded = flexpolyline.decode(poly)
            # Sections share their joint point; drop the duplicate.
            if points and decoded and points[-1] == decoded[0]:
                decoded = decoded[1:]
            points.extend(decoded)

            summary = section.get("summary", {})
            sec_len = float(summary.get("length", 0) or 0)
            sec_dur = float(summary.get("duration", 0) or 0)
            spans = section.get("spans") or []
            spans_all.extend(spans)
            if spans and all("length" in s and "duration" in s for s in spans):
                for s in spans:
                    cum_m += float(s["length"])
                    cum_s += float(s["duration"])
                    anchors.append((cum_m / METERS_PER_MILE, cum_s))
            else:
                cum_m += sec_len
                cum_s += sec_dur
                anchors.append((cum_m / METERS_PER_MILE, cum_s))
            length_m += sec_len
            duration_s += sec_dur
        if len(points) < 2 or length_m <= 0:
            continue
        routes.append(
            ProviderRoute(
                provider_id=raw.get("id") or f"here_{idx}",
                summary=_summarise(spans_all, f"Route {idx}"),
                distance_miles=length_m / METERS_PER_MILE,
                duration_seconds=duration_s,
                points=points,
                anchors=anchors,
            )
        )
    return routes


class HereClient:
    def __init__(self, api_key: str, session: Optional[requests.Session] = None, countries: str = ""):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.countries = countries

    def _get(self, url: str, params: dict, error_cls):
        if not self.api_key:
            raise error_cls("HERE_API_KEY is not configured on the server.", retryable=False)
        try:
            resp = self.session.get(url, params={**params, "apiKey": self.api_key}, timeout=TIMEOUT)
        except requests.Timeout:
            raise error_cls("The routing provider timed out. Please try again.")
        except requests.RequestException:
            raise error_cls("Could not reach the routing provider. Please try again.")
        if resp.status_code == 429:
            raise error_cls("The routing provider rate limit was reached. Please wait a moment and retry.")
        if resp.status_code in (401, 403):
            raise error_cls("The routing provider rejected the API key.", retryable=False)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("title") or resp.json().get("error_description") or ""
            except ValueError:
                detail = ""
            log.warning("HERE error %s: %s", resp.status_code, detail)
            raise error_cls(f"The routing provider returned an error ({resp.status_code}). {detail}".strip(),
                            retryable=resp.status_code >= 500)
        try:
            return resp.json()
        except ValueError:
            raise error_cls("The routing provider returned an unreadable response.")

    def search(self, query: str, limit: int = 5) -> list[Location]:
        params = {"q": query, "limit": limit}
        if self.countries:
            params["in"] = f"countryCode:{self.countries}"
        data = self._get(GEOCODE_URL, params, RoutingProviderError)
        results = []
        for item in data.get("items", []):
            pos = item.get("position")
            if not pos:
                continue
            label = (item.get("address") or {}).get("label") or item.get("title") or query
            results.append(Location(label, float(pos["lat"]), float(pos["lng"])))
        return results

    def geocode(self, query: str, field: str) -> Location:
        found = self.search(query, limit=1)
        if not found:
            raise LocationNotFound(f"We couldn't find \u201c{query}\u201d. Try a city and state or a full address.", field=field)
        return found[0]

    def routes(self, origin: Location, destination: Location, alternatives: int = 2) -> list[ProviderRoute]:
        params = {
            "transportMode": "truck",
            "origin": f"{origin.lat},{origin.lng}",
            "destination": f"{destination.lat},{destination.lng}",
            "alternatives": alternatives,
            "return": "polyline,summary",
            "spans": "length,duration,names,routeNumbers",
            "lang": "en-US",
        }
        data = self._get(ROUTING_URL, params, RoutingProviderError)
        routes = parse_routes(data)
        if not routes:
            raise NoRoutesFound("No truck route was found between these locations.")
        return routes
