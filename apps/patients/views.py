from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import filters, status, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.patients.models import Patient
from apps.patients.serializers import PatientSerializer
from common.permissions import IsOwner


@extend_schema_view(
    list=extend_schema(
        tags=["Patients"],
        summary="List authenticated user's patients",
        description="Returns paginated patient records created by the authenticated user.",
    ),
    create=extend_schema(
        tags=["Patients"],
        summary="Create a patient",
        description=(
            "Creates a patient owned by the authenticated user. Client-supplied `created_by` "
            "values are ignored."
        ),
        responses={
            status.HTTP_201_CREATED: PatientSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Validation error."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Authentication required."),
        },
    ),
    retrieve=extend_schema(
        tags=["Patients"],
        summary="Retrieve a patient",
        description="Retrieves a single patient record owned by the authenticated user.",
    ),
    update=extend_schema(
        tags=["Patients"],
        summary="Update a patient",
        description="Fully updates a patient record owned by the authenticated user.",
    ),
    partial_update=extend_schema(
        tags=["Patients"],
        summary="Partially update a patient",
        description="Partially updates a patient record owned by the authenticated user.",
    ),
    destroy=extend_schema(
        tags=["Patients"],
        summary="Delete a patient",
        description="Deletes a patient record owned by the authenticated user.",
    ),
)
class PatientViewSet(viewsets.ModelViewSet):
    """CRUD API for user-isolated patient records."""

    serializer_class = PatientSerializer
    permission_classes = [IsAuthenticated, IsOwner]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "phone"]
    ordering_fields = ["id", "name", "date_of_birth", "created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Patient.objects.none()
        return Patient.objects.select_related("created_by").filter(created_by=self.request.user)

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
