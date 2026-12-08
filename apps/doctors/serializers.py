from rest_framework import serializers

from apps.doctors.models import Doctor
from common.validators import validate_phone_number


class DoctorSerializer(serializers.ModelSerializer):
    """Serializer for Doctor CRUD with email, phone, and experience validation."""

    created_by = serializers.PrimaryKeyRelatedField(read_only=True)
    experience_years = serializers.IntegerField(min_value=0, max_value=80)

    class Meta:
        model = Doctor
        fields = (
            "id",
            "created_by",
            "name",
            "email",
            "phone",
            "specialization",
            "experience_years",
            "hospital",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_by", "created_at", "updated_at")

    def _validate_non_blank(self, value: str, field_label: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError(f"{field_label} cannot be blank.")
        return cleaned

    def validate_name(self, value: str) -> str:
        return self._validate_non_blank(value, "Doctor name")

    def validate_specialization(self, value: str) -> str:
        return self._validate_non_blank(value, "Specialization")

    def validate_hospital(self, value: str) -> str:
        return self._validate_non_blank(value, "Hospital")

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        queryset = Doctor.objects.filter(email__iexact=normalized)
        if self.instance is not None:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("A doctor with this email address already exists.")
        return normalized

    def validate_phone(self, value: str) -> str:
        return validate_phone_number(value)
