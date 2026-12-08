from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.doctors.models import Doctor
from apps.mappings.models import PatientDoctorMapping
from apps.patients.models import Patient


class OwnedPatientPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):
    """Restrict writable patient references strictly to records owned by the request user."""

    def get_queryset(self):
        request = self.context.get("request")
        if request is None or not request.user or not request.user.is_authenticated:
            return Patient.objects.none()
        return Patient.objects.select_related("created_by").filter(created_by=request.user)


class MappingPatientSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ("id", "name")


class MappingDoctorSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Doctor
        fields = (
            "id",
            "name",
            "email",
            "phone",
            "specialization",
            "experience_years",
            "hospital",
        )


class PatientDoctorMappingSerializer(serializers.ModelSerializer):
    """Serializer for creating and listing patient-doctor assignments."""

    patient = OwnedPatientPrimaryKeyRelatedField()
    doctor = serializers.PrimaryKeyRelatedField(queryset=Doctor.objects.all())
    patient_details = MappingPatientSummarySerializer(source="patient", read_only=True)
    doctor_details = MappingDoctorSummarySerializer(source="doctor", read_only=True)

    class Meta:
        model = PatientDoctorMapping
        fields = (
            "id",
            "patient",
            "doctor",
            "patient_details",
            "doctor_details",
            "assigned_at",
        )
        read_only_fields = ("id", "patient_details", "doctor_details", "assigned_at")
        # Run ownership check in validate() before checking duplicate mapping to prevent
        # unauthorized users from probing whether a (patient, doctor) pair already exists.
        validators = []

    def validate(self, attrs: dict) -> dict:
        request = self.context.get("request")
        patient = attrs["patient"]
        doctor = attrs["doctor"]

        if request is not None and patient.created_by_id != request.user.id:
            raise PermissionDenied("You do not have permission to assign doctors to this patient.")

        if PatientDoctorMapping.objects.filter(patient=patient, doctor=doctor).exists():
            raise serializers.ValidationError(
                {"non_field_errors": ["This doctor is already assigned to the specified patient."]}
            )

        return attrs

    def create(self, validated_data: dict) -> PatientDoctorMapping:
        with transaction.atomic():
            return super().create(validated_data)


class AssignedDoctorEntrySerializer(serializers.Serializer):
    mapping_id = serializers.IntegerField()
    assigned_at = serializers.DateTimeField()
    doctor = MappingDoctorSummarySerializer()


class PatientAssignedDoctorsResponseSerializer(serializers.Serializer):
    patient = MappingPatientSummarySerializer()
    count = serializers.IntegerField()
    doctors = AssignedDoctorEntrySerializer(many=True)
