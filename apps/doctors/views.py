from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import filters, status, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.doctors.models import Doctor
from apps.doctors.serializers import DoctorSerializer
from common.permissions import IsCreatorOrAdminOrReadOnly


@extend_schema_view(
    list=extend_schema(
        tags=["Doctors"],
        summary="List all doctors",
        description=(
            "Returns a paginated list of doctors visible to all authenticated users. "
            "Supports case-insensitive specialization filtering and keyword search."
        ),
        parameters=[
            OpenApiParameter(
                name="specialization",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filter doctors by specialization (case-insensitive substring match).",
            ),
            OpenApiParameter(
                name="search",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Search across doctor name, specialization, and hospital.",
            ),
            OpenApiParameter(
                name="ordering",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description=(
                    "Order by id, name, experience_years, or created_at "
                    "(prefix `-` for descending)."
                ),
            ),
        ],
    ),
    create=extend_schema(
        tags=["Doctors"],
        summary="Create a doctor",
        description="Creates a new doctor record with `created_by` set to the authenticated user.",
        responses={
            status.HTTP_201_CREATED: DoctorSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Validation error."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Authentication required."),
        },
    ),
    retrieve=extend_schema(
        tags=["Doctors"],
        summary="Retrieve a doctor",
        description="Retrieves a doctor record. Accessible to any authenticated user.",
    ),
    update=extend_schema(
        tags=["Doctors"],
        summary="Update a doctor",
        description="Fully updates a doctor record. Restricted to the creator or an administrator.",
    ),
    partial_update=extend_schema(
        tags=["Doctors"],
        summary="Partially update a doctor",
        description=(
            "Partially updates a doctor record. Restricted to the creator or an administrator."
        ),
    ),
    destroy=extend_schema(
        tags=["Doctors"],
        summary="Delete a doctor",
        description="Deletes a doctor record. Restricted to the creator or an administrator.",
    ),
)
class DoctorViewSet(viewsets.ModelViewSet):
    """CRUD API for doctors with creator/admin write permissions and search/filtering."""

    serializer_class = DoctorSerializer
    permission_classes = [IsAuthenticated, IsCreatorOrAdminOrReadOnly]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "specialization", "hospital"]
    ordering_fields = ["id", "name", "experience_years", "created_at"]

    def get_queryset(self):
        queryset = Doctor.objects.select_related("created_by").all()
        specialization = self.request.query_params.get("specialization")
        if specialization:
            queryset = queryset.filter(specialization__icontains=specialization.strip())
        return queryset

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
