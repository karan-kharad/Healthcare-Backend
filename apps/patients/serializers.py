from rest_framework import serializers

from apps.patients.models import Patient
from common.validators import validate_date_of_birth, validate_phone_number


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

    def validate_phone(self, value: str) -> str:
        return validate_phone_number(value)

    def validate_date_of_birth(self, value):
        return validate_date_of_birth(value)
