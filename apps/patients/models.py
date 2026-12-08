from django.conf import settings
from django.db import models

from common.validators import validate_date_of_birth, validate_phone_number


class Patient(models.Model):
    """Patient record owned by the creating user."""

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"
        OTHER = "other", "Other"
        PREFER_NOT_TO_SAY = "prefer_not_to_say", "Prefer not to say"

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="patients",
    )
    name = models.CharField(max_length=150)
    date_of_birth = models.DateField(validators=[validate_date_of_birth])
    gender = models.CharField(max_length=20, choices=Gender.choices)
    phone = models.CharField(max_length=20, validators=[validate_phone_number])
    address = models.TextField()
    medical_history = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["created_by", "created_at"], name="patient_owner_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.name} (Patient #{self.pk})"
