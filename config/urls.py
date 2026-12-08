"""URL configuration for the healthcare backend project."""

from django.contrib import admin
from django.db import DatabaseError, connections
from django.urls import include, path
from drf_spectacular.utils import OpenApiResponse, extend_schema
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckResponseSerializer(serializers.Serializer):
    """OpenAPI schema for service health status."""

    status = serializers.CharField()
    database = serializers.CharField()


class HealthCheckView(APIView):
    """Public health check endpoint verifying application and database connectivity."""

    permission_classes = [AllowAny]
    throttle_classes = []

    @extend_schema(
        tags=["Health"],
        summary="Health check",
        description="Returns service health and database connectivity status.",
        responses={
            status.HTTP_200_OK: HealthCheckResponseSerializer,
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(
                response=HealthCheckResponseSerializer,
                description="Database unreachable.",
            ),
        },
    )
    def get(self, request) -> Response:
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
            return Response({"status": "ok", "database": "ok"}, status=status.HTTP_200_OK)
        except DatabaseError:
            return Response(
                {"status": "degraded", "database": "unavailable"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/patients/", include("apps.patients.urls")),
    path("api/doctors/", include("apps.doctors.urls")),
    path("api/mappings/", include("apps.mappings.urls")),
    path(
        "api/schema/",
        SpectacularAPIView.as_view(permission_classes=[AllowAny]),
        name="schema",
    ),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[AllowAny]),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="schema", permission_classes=[AllowAny]),
        name="redoc",
    ),
]

handler404 = "common.exceptions.custom_page_not_found_view"
handler500 = "common.exceptions.custom_server_error_view"
