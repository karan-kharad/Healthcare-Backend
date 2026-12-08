from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from common.validators import validate_phone_number


class Doctor(models.Model):
    """Doctor directory record managed by its creator or administrators."""

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="doctors",
    )
    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, validators=[validate_phone_number])
    specialization = models.CharField(max_length=120, db_index=True)
    experience_years = models.PositiveIntegerField(validators=[MinValueValidator(0)])
    hospital = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["specialization"], name="doctor_specialization_idx"),
            models.Index(fields=["name"], name="doctor_name_idx"),
        ]

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} ({self.specialization})"
