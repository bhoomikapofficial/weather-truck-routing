"""Open-Meteo forecast client (https://open-meteo.com).

Why Open-Meteo: no key for non-commercial use, hourly wind / rain / snowfall,
batched multi-location requests, and a 16-day horizon (we need 0-48 h).
Values are requested in the provider's native units (mm, cm) and converted here
so the inch/hour precision is not lost to provider-side rounding.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Callable, Iterable, Optional

import requests

from common.errors import WeatherProviderError
from .series import HourlySeries, cm_to_in, mm_to_in

log = logging.getLogger(__name__)

FREE_URL = "https://api.open-meteo.com/v1/forecast"
PAID_URL = "https://customer-api.open-meteo.com/v1/forecast"
HOURLY = "wind_speed_10m,wind_gusts_10m,rain,snowfall"
CHUNK_SIZE = 1000
MAX_WORKERS = 1
TIMEOUT = (5, 25)
CACHE_SECONDS = 20 * 60


def coord_key(lat: float, lng: float) -> tuple[float, float]:
    return (round(lat, 2), round(lng, 2))


def parse_location(payload: dict) -> HourlySeries:
    hourly = payload["hourly"]
    times = hourly["time"]
    if not times:
        raise ValueError("empty hourly series")

    def col(name, conv=lambda v: v):
        return [None if v is None else conv(v) for v in hourly.get(name, [None] * len(times))]

    return HourlySeries(
        t0=int(times[0]),
        wind=col("wind_speed_10m", lambda v: round(float(v), 1)),
        gust=col("wind_gusts_10m", lambda v: round(float(v), 1)),
        rain=col("rain", lambda v: mm_to_in(float(v))),
        snow=col("snowfall", lambda v: cm_to_in(float(v))),
    )


def parse_response(payload, keys: list) -> tuple[dict, dict]:
    """Map a (single or multi-location) response onto our coordinate keys."""
    items = payload if isinstance(payload, list) else [payload]
    series, errors = {}, {}
    for key, item in zip(keys, items):
        try:
            series[key] = parse_location(item)
        except (KeyError, ValueError, TypeError) as exc:
            errors[key] = f"Unreadable forecast ({exc})"
    for key in keys[len(items):]:
        errors[key] = "The provider returned no forecast for this location."
    return series, errors


class OpenMeteoClient:
    def __init__(self, api_key: str = "", session: Optional[requests.Session] = None,
                 cache=None, clock: Callable[[], float] = time.time):
        self.api_key = api_key
        self.session = session or requests.Session()
        self.cache = cache  # any object with get(key) / set(key, value, timeout)
        self.clock = clock

    # -- public ------------------------------------------------------------
    def fetch(self, points: Iterable[tuple[float, float]], start: date, end: date) -> tuple[dict, dict]:
        """Return ({key: HourlySeries}, {key: error message}).

        Individual chunk failures become per-location errors (those checkpoints
        are marked unavailable). Only a total failure raises.
        """
        keys = sorted({coord_key(*p) for p in points})
        series, errors, missing = {}, {}, []
        for key in keys:
            hit = self._cache_get(key, start, end)
            if hit is not None:
                series[key] = hit
            else:
                missing.append(key)

        chunks = [missing[i:i + CHUNK_SIZE] for i in range(0, len(missing), CHUNK_SIZE)]
        first_error: Optional[WeatherProviderError] = None
        if chunks:
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                futures = [(chunk, pool.submit(self._fetch_chunk, chunk, start, end)) for chunk in chunks]
                for chunk, fut in futures:
                    try:
                        s, e = fut.result()
                    except WeatherProviderError as exc:
                        first_error = first_error or exc
                        for key in chunk:
                            errors[key] = exc.message
                        continue
                    series.update(s)
                    errors.update(e)
                    for key, value in s.items():
                        self._cache_set(key, start, end, value)

        if missing and not any(k in series for k in missing) and first_error:
            raise first_error
        return series, errors

    # -- internals -----------------------------------------------------------
    def _cache_key(self, key, start, end):
        return f"om:{key[0]}:{key[1]}:{start}:{end}"

    def _cache_get(self, key, start, end):
        return self.cache.get(self._cache_key(key, start, end)) if self.cache is not None else None

    def _cache_set(self, key, start, end, value):
        if self.cache is not None:
            self.cache.set(self._cache_key(key, start, end), value, CACHE_SECONDS)

    def _fetch_chunk(self, keys: list, start: date, end: date):
        params = {
            "latitude": ",".join(f"{k[0]:.2f}" for k in keys),
            "longitude": ",".join(f"{k[1]:.2f}" for k in keys),
            "hourly": HOURLY,
            "wind_speed_unit": "mph",
            "timezone": "GMT",
            "timeformat": "unixtime",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        url = PAID_URL if self.api_key else FREE_URL
        if self.api_key:
            params["apikey"] = self.api_key

        last = "The weather provider could not be reached."
        for attempt in range(3):
            try:
                resp = self.session.get(url, params=params, timeout=TIMEOUT)
            except requests.Timeout:
                last = "The weather provider timed out."
            except requests.RequestException:
                last = "Could not reach the weather provider."
            else:
                if resp.status_code == 200:
                    try:
                        return parse_response(resp.json(), keys)
                    except ValueError:
                        last = "The weather provider returned an unreadable response."
                elif resp.status_code == 429:
                    last = "The weather provider rate limit was reached. Please wait a moment and retry."
                elif resp.status_code == 400:
                    reason = ""
                    try:
                        reason = resp.json().get("reason", "")
                    except ValueError:
                        pass
                    raise WeatherProviderError(f"The weather provider rejected the request. {reason}".strip(), retryable=False)
                else:
                    last = f"The weather provider returned an error ({resp.status_code})."
            time.sleep(0.5 * (attempt + 1))
        raise WeatherProviderError(last)
