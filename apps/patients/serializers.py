from django.utils import timezone
from rest_framework import serializers

from apps.patients.models import Patient
from common.validators import validate_phone_number


class NormalizedChoiceField(serializers.ChoiceField):
    """ChoiceField that normalizes case/whitespace on string inputs before validation."""

    def to_internal_value(self, data):
        if isinstance(data, str):
            data = data.strip().lower()
        return super().to_internal_value(data)


class PatientSerializer(serializers.ModelSerializer):
    """Serializer for Patient CRUD with ownership protection and field validation."""

    created_by = serializers.PrimaryKeyRelatedField(read_only=True)
    gender = NormalizedChoiceField(choices=Patient.Gender.choices)

    class Meta:
        model = Patient
        fields = (
            "id",
            "created_by",
            "name",
            "date_of_birth",
            "gender",
            "phone",
            "address",
            "medical_history",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_by", "created_at", "updated_at")

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Patient name cannot be blank.")
        return cleaned

    def validate_address(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Address cannot be blank.")
        return cleaned

    def validate_phone(self, value: str) -> str:
        return validate_phone_number(value)

    def validate_date_of_birth(self, value):
        today = timezone.localdate()
        if value > today:
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        if value.year < today.year - 150:
            raise serializers.ValidationError(
                "Date of birth is outside a realistic human age range."
            )
        return value
