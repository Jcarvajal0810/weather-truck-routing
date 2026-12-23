"""Every error leaves the API as Problem Details (RFC 9457) with a stable `code`."""

import logging
from typing import Any

from django.http import HttpRequest, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from trips.application.ports import InvalidTrip, NoRouteFound, ProviderUnavailable

from .middleware import request_id

logger = logging.getLogger(__name__)


def _problem(status_code: int, code: str, title: str, **extra: Any) -> dict[str, Any]:
    return {
        "type": "about:blank",
        "title": title,
        "status": status_code,
        "code": code,
        "requestId": request_id.get(),
        **extra,
    }


def problem_details(error: Exception, context: dict[str, Any]) -> Response | None:
    match error:
        case NoRouteFound():
            body = _problem(422, "NO_ROUTE", str(error))
        case InvalidTrip():
            body = _problem(422, "INVALID_TRIP", str(error))
        case ProviderUnavailable():
            logger.warning("Provider failure: %s", error)
            title = f"{error.provider} is not answering right now. Try again in a minute."
            body = _problem(503, "PROVIDER_UNAVAILABLE", title)
        case exceptions.ValidationError():
            title = "Check the highlighted fields."
            body = _problem(400, "INVALID_INPUT", title, errors=error.detail)
        case exceptions.Throttled():
            title = "Too many requests. Wait a moment and try again."
            body = _problem(429, "RATE_LIMITED", title)
        case exceptions.APIException():
            body = _problem(error.status_code, "BAD_REQUEST", str(error.detail))
        case _:
            return None  # Unexpected: Django logs it and answers through server_error.
    default = exception_handler(error, context)
    headers = dict(default.headers) if default is not None else {}
    return Response(
        body,
        status=body["status"],
        headers={k: v for k, v in headers.items() if k in {"Retry-After", "Allow"}},
        content_type="application/problem+json",
    )


def not_found(_request: HttpRequest, exception: Exception) -> JsonResponse:  # noqa: ARG001
    return JsonResponse(_problem(404, "NOT_FOUND", "This address does not exist."), status=404)


def server_error(_request: HttpRequest) -> JsonResponse:
    code = status.HTTP_500_INTERNAL_SERVER_ERROR
    return JsonResponse(_problem(code, "INTERNAL", "Something broke on our side."), status=code)
