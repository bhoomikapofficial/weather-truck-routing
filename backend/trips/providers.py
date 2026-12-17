
"""Builds provider clients from Django settings."""
from __future__ import annotations

from functools import lru_cache

from django.conf import settings
from django.core.cache import cache

from routing.tomtom import TomTomClient
from weather.open_meteo import OpenMeteoClient
from .services import AnalysisConfig


@lru_cache(maxsize=1)
def tomtom_client() -> TomTomClient:
    return TomTomClient(
        settings.TOMTOM_API_KEY,
        countries=settings.GEOCODE_COUNTRIES,
    )


@lru_cache(maxsize=1)
def weather_client() -> OpenMeteoClient:
    return OpenMeteoClient(
        settings.OPEN_METEO_API_KEY,
        cache=cache,
    )


def analysis_config() -> AnalysisConfig:
    return AnalysisConfig(
        wind_metric=settings.WEATHER_WIND_METRIC,
        exclude_no_travel=settings.EXCLUDE_NO_TRAVEL_ROUTES,
        heat_max_points=settings.HEATMAP_MAX_POINTS,
    )
