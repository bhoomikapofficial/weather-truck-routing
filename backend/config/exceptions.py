from __future__ import annotations

import logging

from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from common.errors import AppError

log = logging.getLogger(__name__)


def _first_message(detail) -> str:
    if isinstance(detail, (list, tuple)) and detail:
        return _first_message(detail[0])
    return str(detail)


def api_exception_handler(exc, context):
    """One consistent error shape: {"error": {code, message, field?, fields?, retryable}}."""
    if isinstance(exc, AppError):
        body = {"code": exc.code, "message": exc.message, "retryable": exc.retryable}
        if exc.field:
            body["field"] = exc.field
            body["fields"] = {exc.field: exc.message}
        return Response({"error": body}, status=exc.http_status)

    if isinstance(exc, ValidationError):
        detail = exc.detail if isinstance(exc.detail, dict) else {"non_field_errors": exc.detail}
        fields = {k: _first_message(v) for k, v in detail.items()}
        return Response(
            {"error": {"code": "validation_error", "message": "Please correct the highlighted fields.",
                       "fields": fields, "retryable": False}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    response = exception_handler(exc, context)
    if response is not None:
        message = _first_message(response.data.get("detail", "Request failed.")) if isinstance(response.data, dict) else "Request failed."
        return Response({"error": {"code": "request_error", "message": message, "retryable": response.status_code == 429}},
                        status=response.status_code)

    log.exception("Unhandled error", exc_info=exc)
    return Response({"error": {"code": "internal_error", "message": "Something went wrong on our side. Please try again.",
                               "retryable": True}}, status=500)
