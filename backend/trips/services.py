"""Trip analysis pipeline.

geocode -> routes -> checkpoints + ETAs -> weather at each ETA -> risk ->
route metrics -> ranking -> heatmap series.

Providers are injected, so the whole pipeline is testable without a network.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Optional

from common.errors import TripValidationError
from risk.metrics import compute_route_metrics, segment_bounds
from risk.recommend import RouteScore, rank_routes
from risk.rules import RISK_SCORE, Risk, assess
from routing.geometry import decimate, haversine_miles
from routing.profile import RouteProfile, checkpoint_distances
from routing.types import Location
from weather.open_meteo import coord_key

HOUR = 3600
FORECAST_HOURS = 48
GEOMETRY_POINTS = 1200
VALID_INTERVALS = (10, 25, 50)
UTC = timezone.utc


@dataclass(frozen=True)
class LocationInput:
    label: str
    lat: Optional[float] = None
    lng: Optional[float] = None


@dataclass(frozen=True)
class TripRequest:
    origin: LocationInput
    destination: LocationInput
    departure: datetime  # timezone-aware
    load_weight_lb: float
    interval_miles: int


@dataclass(frozen=True)
class AnalysisConfig:
    wind_metric: str = "sustained"  # or "gust"
    exclude_no_travel: bool = True
    heat_max_points: int = 160
    heat_min_spacing_miles: float = 15.0


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve(inp: LocationInput, geocoder, field: str) -> Location:
    if inp.lat is not None and inp.lng is not None:
        return Location(inp.label, inp.lat, inp.lng)
    return geocoder.geocode(inp.label, field)


def _wind_value(sample, metric: str):
    if sample is None:
        return None
    return sample.gust_mph if metric == "gust" else sample.wind_mph


def _lookup(series_map: dict, errors: dict, key, epoch: int):
    """Return (sample, issue). A sample is only returned when it is complete."""
    series = series_map.get(key)
    if series is None:
        return None, errors.get(key, "No forecast was returned for this location.")
    sample = series.at(epoch)
    if sample is None:
        return None, "Estimated arrival is outside the available forecast window."
    return sample, None


def _heat_spacing(profiles: list, config: AnalysisConfig) -> float:
    total = sum(p.total_miles for p in profiles)
    return max(config.heat_min_spacing_miles, total / max(config.heat_max_points, 1))


def _heat_keys(profiles: list, config: AnalysisConfig) -> list:
    spacing = _heat_spacing(profiles, config)
    keys = {}
    for profile in profiles:
        for d in checkpoint_distances(profile.total_miles, spacing):
            lat, lng = profile.position_at(d)
            keys[(round(lat, 1), round(lng, 1))] = None
    return list(keys)


def _heat_point(key, series_map, errors, dep_epoch: int, load_lb: float, metric: str) -> dict:
    series = series_map.get(key)
    wind, rain, snow = [], [], []
    levels = {"combined": [], "wind": [], "rain": [], "snow": []}
    for h in range(FORECAST_HOURS + 1):
        sample = series.at(dep_epoch + h * HOUR) if series else None
        w = _wind_value(sample, metric)
        r = sample.rain_in_hr if sample else None
        s = sample.snow_in_hr if sample else None
        a = assess(w, r, s, load_lb)
        wind.append(None if w is None else round(w, 1))
        rain.append(None if r is None else round(r, 3))
        snow.append(None if s is None else round(s, 3))
        levels["combined"].append(int(a.overall) if a.overall else 0)
        levels["wind"].append(int(a.wind) if a.wind else 0)
        levels["rain"].append(int(a.rain) if a.rain else 0)
        levels["snow"].append(int(a.snow) if a.snow else 0)
    return {"lat": key[0], "lng": key[1], "wind": wind, "rain": rain, "snow": snow, "levels": levels}


def analyze_trip(
    req: TripRequest,
    *,
    geocoder,
    router,
    weather_fetch: Callable,
    config: AnalysisConfig = AnalysisConfig(),
    now: Optional[datetime] = None,
) -> dict:
    now = now or datetime.now(UTC)
    if req.interval_miles not in VALID_INTERVALS:
        raise TripValidationError("Choose a checkpoint interval of 10, 25 or 50 miles.", field="checkpoint_interval_miles")
    if not req.load_weight_lb or req.load_weight_lb <= 0:
        raise TripValidationError("Load weight must be greater than zero.", field="load_weight_lb")

    origin = _resolve(req.origin, geocoder, "origin")
    destination = _resolve(req.destination, geocoder, "destination")
    if haversine_miles((origin.lat, origin.lng), (destination.lat, destination.lng)) < 0.25:
        raise TripValidationError("Destination must be different from the origin.", field="destination")

    provider_routes = router.routes(origin, destination, alternatives=2)[:3]
    profiles = [RouteProfile(r) for r in provider_routes]
    dep_epoch = int(req.departure.timestamp())

    # ---- checkpoints and ETAs -------------------------------------------------
    skeletons = []
    for i, (route, profile) in enumerate(zip(provider_routes, profiles), start=1):
        route_id = f"route_{i}"
        dists = checkpoint_distances(profile.total_miles, req.interval_miles)
        cps = []
        for j, d in enumerate(dists, start=1):
            lat, lng = profile.position_at(d)
            kind = "origin" if j == 1 else ("destination" if j == len(dists) else "checkpoint")
            cps.append({
                "checkpoint_id": f"{route_id}_cp_{j}",
                "sequence": j,
                "kind": kind,
                "distance_from_origin_miles": round(d, 2),
                "latitude": round(lat, 5),
                "longitude": round(lng, 5),
                "_epoch": dep_epoch + int(round(profile.seconds_at(d))),
                "_dist": d,
            })
        skeletons.append((route_id, route, profile, cps))

    # ---- one batched weather request for every checkpoint + the heatmap ----
    heat_keys = _heat_keys(profiles, config)
    cp_keys = {coord_key(c["latitude"], c["longitude"]) for _, _, _, cps in skeletons for c in cps}
    all_points = sorted(cp_keys | set(heat_keys))

    max_seconds = max(p.total_seconds for p in profiles)
    start = datetime.fromtimestamp(dep_epoch - HOUR, tz=UTC).date()
    end_dt = datetime.fromtimestamp(dep_epoch + max(max_seconds, FORECAST_HOURS * HOUR) + HOUR, tz=UTC)
    end = max(start, min(end_dt.date(), now.date() + timedelta(days=15)))
    series_map, errors = weather_fetch(all_points, start, end)

    # ---- risk per checkpoint, metrics per route ---------------------------------
    routes_out, scores, warnings = [], [], []
    for idx, (route_id, route, profile, cps) in enumerate(skeletons, start=1):
        label = f"Route {idx}"
        risks = []
        for c in cps:
            key = coord_key(c["latitude"], c["longitude"])
            sample, issue = _lookup(series_map, errors, key, c["_epoch"])
            wind = _wind_value(sample, config.wind_metric)
            a = assess(wind, sample.rain_in_hr if sample else None, sample.snow_in_hr if sample else None,
                       req.load_weight_lb)
            if a.overall is None and issue is None:
                issue = "The forecast is missing wind, rain or snow values for this hour."
            risks.append(a.overall)
            c["estimated_arrival"] = iso(c["_epoch"])
            c["weather"] = {
                "wind_mph": None if sample is None else sample.wind_mph,
                "gust_mph": None if sample is None else sample.gust_mph,
                "rain_in_hr": None if sample is None else sample.rain_in_hr,
                "snow_in_hr": None if sample is None else sample.snow_in_hr,
                "wind_basis": config.wind_metric,
                "forecast_timestamp": None if sample is None else iso(sample.timestamp),
                "source": "Open-Meteo",
            }
            c["risk"] = {
                "wind": a.wind.label if a.wind else "Unavailable",
                "rain": a.rain.label if a.rain else "Unavailable",
                "snow": a.snow.label if a.snow else "Unavailable",
                "overall": a.overall.label if a.overall else "Unavailable",
                "overall_level": int(a.overall) if a.overall else 0,
            }
            c["load_rule_applied"] = a.load_rule.description if a.load_rule else None
            c["weather_data_status"] = "available" if a.overall else "unavailable"
            c["weather_issue"] = None if a.overall else issue

        dists = [c["_dist"] for c in cps]
        for c, (lo, hi) in zip(cps, segment_bounds(dists, profile.total_miles)):
            c["represents_from_miles"], c["represents_to_miles"] = round(lo, 2), round(hi, 2)
            del c["_epoch"], c["_dist"]

        m = compute_route_metrics(dists, risks, profile.total_miles)
        unavailable_cps = sum(1 for r in risks if r is None)
        if unavailable_cps:
            warnings.append(f"{label}: weather data is unavailable at {unavailable_cps} of {len(cps)} checkpoints.")

        duration_min = profile.total_seconds / 60.0
        scores.append(RouteScore(route_id, label, idx, m["has_no_travel"], m["severe_miles"], m["high_miles"],
                                 m["average_risk_score"], duration_min))
        routes_out.append({
            "route_id": route_id,
            "label": label,
            "provider_route_id": route.provider_id,
            "summary": route.summary,
            "distance_miles": round(profile.total_miles, 1),
            "duration_minutes": round(duration_min),
            "estimated_arrival": iso(dep_epoch + profile.total_seconds),
            "checkpoint_count": len(cps),
            "unavailable_checkpoints": unavailable_cps,
            "no_travel_checkpoints": sum(1 for r in risks if r == Risk.NO_TRAVEL),
            **m,
            "geometry": [[round(la, 5), round(ln, 5)] for la, ln in decimate(route.points, GEOMETRY_POINTS)],
            "checkpoints": cps,
        })

    ranking = rank_routes(scores, exclude_no_travel=config.exclude_no_travel)
    order = {rid: n for n, rid in enumerate(ranking.ordered_ids, start=1)}
    routes_out.sort(key=lambda r: order[r["route_id"]])
    for r in routes_out:
        r["rank"] = order[r["route_id"]]
        r["is_recommended"] = r["route_id"] == ranking.recommended_id
        r["excluded_from_recommendation"] = r["route_id"] in ranking.excluded_ids

    if len(routes_out) < 3:
        warnings.insert(0, f"The routing provider returned {len(routes_out)} route alternative"
                           f"{'s' if len(routes_out) != 1 else ''}, not three. Only real routes are shown.")

    heat_points = [_heat_point(k, series_map, errors, dep_epoch, req.load_weight_lb, config.wind_metric)
                   for k in heat_keys]
    heat_available = any(any(v for v in p["levels"]["combined"]) or any(v for v in p["levels"]["wind"])
                         for p in heat_points)

    return {
        "trip": {
            "origin": origin.label,
            "destination": destination.label,
            "origin_location": {"latitude": origin.lat, "longitude": origin.lng},
            "destination_location": {"latitude": destination.lat, "longitude": destination.lng},
            "departure_datetime": iso(dep_epoch),
            "load_weight_lb": req.load_weight_lb,
            "checkpoint_interval_miles": req.interval_miles,
        },
        "recommended_route_id": ranking.recommended_id,
        "best_available_route_id": ranking.best_available_id,
        "recommendation_status": ranking.status,
        "recommendation_reason": ranking.reason,
        "routes_returned": len(routes_out),
        "routes": routes_out,
        "warnings": warnings,
        "forecast_window_hours": FORECAST_HOURS,
        "heatmap": {
            "available": heat_available,
            "start": iso(dep_epoch),
            "hours": FORECAST_HOURS + 1,
            "step_minutes": 60,
            "radius_miles": round(max(_heat_spacing(profiles, config) * 0.9, 12.0), 1),
            "layers": ["combined", "wind", "rain", "snow"],
            "points": heat_points,
        },
        "methodology": {
            "risk_scores": {risk.label: score for risk, score in RISK_SCORE.items()},
            "wind_basis": config.wind_metric,
            "eta": "Elapsed time at each checkpoint is interpolated from the routing provider's per-span "
                   "durations (traffic-free, truck profile) and added to the departure time.",
            "weather_hour": "The forecast hour nearest to the checkpoint's estimated arrival is used.",
            "boundaries": "Lower-inclusive, upper-exclusive bands; rain >1.00 and snow >3.0 in/hr are No Travel.",
        },
    }
