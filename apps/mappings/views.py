from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.mappings.models import PatientDoctorMapping
from apps.mappings.serializers import (
    MappingDoctorSummarySerializer,
    PatientAssignedDoctorsResponseSerializer,
    PatientDoctorMappingSerializer,
)
from apps.patients.models import Patient
from common.permissions import IsMappingPatientOwner


def _get_patient_assigned_doctors_response(patient_id: int, user) -> Response:
    """Shared helper to fetch doctors assigned to a user-owned patient without N+1 queries."""
    patient = get_object_or_404(
        Patient.objects.filter(created_by=user),
        pk=patient_id,
    )
    mappings = list(
        PatientDoctorMapping.objects.select_related("doctor")
        .filter(patient=patient)
        .order_by("-assigned_at", "-id")
    )
    payload = {
        "patient": {"id": patient.id, "name": patient.name},
        "count": len(mappings),
        "doctors": [
            {
                "mapping_id": mapping.id,
                "assigned_at": mapping.assigned_at,
                "doctor": MappingDoctorSummarySerializer(mapping.doctor).data,
            }
            for mapping in mappings
        ],
    }
    return Response(payload, status=status.HTTP_200_OK)


@extend_schema_view(
    get=extend_schema(
        tags=["Mappings"],
        summary="List authorized patient-doctor mappings",
        description=(
            "Lists paginated mappings belonging to patients owned by the authenticated user."
        ),
    ),
    post=extend_schema(
        tags=["Mappings"],
        summary="Assign a doctor to a patient",
        description=(
            "Creates a patient-doctor assignment. Users can only assign doctors to patients "
            "they own; nonexistent or inaccessible patient IDs return `400` consistently to "
            "prevent patient existence disclosure, and duplicate assignments are rejected."
        ),
        examples=[
            OpenApiExample(
                "Assign Doctor Example",
                value={"patient": 1, "doctor": 3},
                request_only=True,
            )
        ],
        responses={
            status.HTTP_201_CREATED: PatientDoctorMappingSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(
                description=(
                    "Invalid or inaccessible patient/doctor reference, or duplicate mapping."
                )
            ),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Authentication required."),
        },
    ),
)
class MappingListCreateView(generics.ListCreateAPIView):
    """List and create patient-doctor mappings scoped to the authenticated user's patients."""

    serializer_class = PatientDoctorMappingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PatientDoctorMapping.objects.none()
        return PatientDoctorMapping.objects.select_related(
            "patient",
            "doctor",
            "patient__created_by",
        ).filter(patient__created_by=self.request.user)


class MappingDetailView(APIView):
    """
    Method-specific detail endpoint per API contract:
    - GET /api/mappings/{id}/ treats `{id}` as `patient_id` and returns assigned doctors.
    - DELETE /api/mappings/{id}/ treats `{id}` as `mapping_id` and removes that assignment.
    """

    permission_classes = [IsAuthenticated, IsMappingPatientOwner]

    @extend_schema(
        tags=["Mappings"],
        summary="Retrieve doctors assigned to a patient",
        description=(
            "Method-specific endpoint behavior: for `GET`, the path parameter `id` represents "
            "`patient_id`. Returns all doctors assigned to that patient "
            "(owned by the current user)."
        ),
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.PATH,
                description="Patient ID (`patient_id`) for GET requests.",
            )
        ],
        responses={
            status.HTTP_200_OK: PatientAssignedDoctorsResponseSerializer,
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Authentication required."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Patient not found."),
        },
    )
    def get(self, request, id: int) -> Response:
        return _get_patient_assigned_doctors_response(patient_id=id, user=request.user)

    @extend_schema(
        tags=["Mappings"],
        summary="Remove a doctor assignment",
        description=(
            "Method-specific endpoint behavior: for `DELETE`, the path parameter `id` represents "
            "the `mapping_id` (`PatientDoctorMapping.id`) to remove."
        ),
        parameters=[
            OpenApiParameter(
                name="id",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.PATH,
                description="Mapping ID (`mapping_id`) for DELETE requests.",
            )
        ],
        responses={
            status.HTTP_204_NO_CONTENT: OpenApiResponse(description="Mapping removed."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Authentication required."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Mapping not found."),
        },
    )
    def delete(self, request, id: int) -> Response:
        mapping = get_object_or_404(
            PatientDoctorMapping.objects.select_related("patient").filter(
                patient__created_by=request.user
            ),
            pk=id,
        )
        self.check_object_permissions(request, mapping)
        mapping.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MappingByPatientView(APIView):
    """Explicitly named endpoint to list doctors assigned to a given patient."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Mappings"],
        summary="Retrieve doctors assigned to a patient (explicit path)",
        description="Explicit alternative to `GET /api/mappings/{patient_id}/`.",
        parameters=[
            OpenApiParameter(
                name="patient_id",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.PATH,
                description="ID of the owned patient.",
            )
        ],
        responses={
            status.HTTP_200_OK: PatientAssignedDoctorsResponseSerializer,
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Authentication required."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Patient not found."),
        },
    )
    def get(self, request, patient_id: int) -> Response:
        return _get_patient_assigned_doctors_response(patient_id=patient_id, user=request.user)
