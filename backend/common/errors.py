"""Application errors that map cleanly onto API responses."""
from __future__ import annotations

from typing import Optional


class AppError(Exception):
    http_status = 500
    code = "internal_error"
    retryable = False

    def __init__(
        self,
        message: str,
        *,
        field: Optional[str] = None,
        retryable: Optional[bool] = None,
        code: Optional[str] = None,
    ):
        super().__init__(message)
        self.message = message
        self.field = field
        if retryable is not None:
            self.retryable = retryable
        if code is not None:
            self.code = code


class TripValidationError(AppError):
    http_status = 400
    code = "validation_error"


class LocationNotFound(AppError):
    http_status = 422
    code = "location_not_found"


class NoRoutesFound(AppError):
    http_status = 422
    code = "no_routes_found"


class RoutingProviderError(AppError):
    http_status = 502
    code = "routing_provider_error"
    retryable = True


class WeatherProviderError(AppError):
    http_status = 502
    code = "weather_provider_error"
    retryable = True
