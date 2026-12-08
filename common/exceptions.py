import logging
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.http import JsonResponse
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)

PG_INTEGRITY_ERROR_MESSAGES = {
    "23505": (
        "Duplicate resource conflict.",
        "A record with these unique details already exists.",
    ),
    "23503": (
        "Invalid resource reference.",
        "The referenced resource does not exist or cannot be linked.",
    ),
    "23502": (
        "Missing required field.",
        "A required value was missing when saving the record.",
    ),
    "23514": (
        "Data constraint violation.",
        "The submitted values violate a database check constraint.",
    ),
}


def _normalize_error_payload(status_code: int, data: Any) -> dict[str, Any]:
    """Build a consistent error response without leaking internal details."""
    if isinstance(data, dict):
        if "detail" in data and len(data) <= 3:
            message = str(data["detail"])
            details = {k: v for k, v in data.items() if k != "detail"}
            if not details:
                details = {"detail": message}
        else:
            message = "Validation failed." if status_code == 400 else "Request failed."
            details = data
    elif isinstance(data, list):
        message = str(data[0]) if data else "Request failed."
        details = {"non_field_errors": data}
    else:
        message = str(data) if data else "Request failed."
        details = {}

    return {
        "success": False,
        "status_code": status_code,
        "error": message,
        "details": details,
    }


def _request_summary(context: dict[str, Any]) -> str:
    request = context.get("request")
    if request is None:
        return "unknown request"
    return f"{getattr(request, 'method', '?')} {getattr(request, 'path', '?')}"


def custom_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """
    Global DRF exception handler ensuring consistent error envelopes and safe
    handling of Django ValidationError, classified IntegrityError, and 500 errors.
    """
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        exc = DRFValidationError(detail=detail)

    response = exception_handler(exc, context)

    if response is not None:
        response.data = _normalize_error_payload(response.status_code, response.data)
        return response

    if isinstance(exc, IntegrityError):
        cause = getattr(exc, "__cause__", None)
        sqlstate = getattr(cause, "sqlstate", None) or getattr(cause, "pgcode", None)
        if sqlstate in PG_INTEGRITY_ERROR_MESSAGES:
            title, detail_msg = PG_INTEGRITY_ERROR_MESSAGES[sqlstate]
            logger.warning(
                "Handled PostgreSQL integrity constraint (%s) on %s.",
                sqlstate,
                _request_summary(context),
            )
            return Response(
                {
                    "success": False,
                    "status_code": status.HTTP_400_BAD_REQUEST,
                    "error": title,
                    "details": {"non_field_errors": [detail_msg]},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        logger.error(
            "Unexpected IntegrityError (sqlstate=%s) on %s.",
            sqlstate or "unknown",
            _request_summary(context),
        )
        if not settings.DEBUG:
            return Response(
                {
                    "success": False,
                    "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "error": "An internal server error occurred.",
                    "details": {},
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        return None

    logger.error(
        "Unhandled %s on %s.",
        exc.__class__.__name__,
        _request_summary(context),
    )
    if not settings.DEBUG:
        return Response(
            {
                "success": False,
                "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                "error": "An internal server error occurred.",
                "details": {},
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    return None


def custom_page_not_found_view(request, exception=None) -> JsonResponse:
    """Consistent JSON 404 handler for unmatched routes."""
    return JsonResponse(
        {
            "success": False,
            "status_code": status.HTTP_404_NOT_FOUND,
            "error": "The requested endpoint or resource was not found.",
            "details": {},
        },
        status=status.HTTP_404_NOT_FOUND,
    )


def custom_server_error_view(request) -> JsonResponse:
    """Consistent JSON 500 handler without exposing stack traces."""
    return JsonResponse(
        {
            "success": False,
            "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
            "error": "An internal server error occurred.",
            "details": {},
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
