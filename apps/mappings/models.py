from django.db import models


class PatientDoctorMapping(models.Model):
    """Many-to-many assignment connecting a Patient and a Doctor."""

    patient = models.ForeignKey(
        "patients.Patient",
        on_delete=models.CASCADE,
        related_name="doctor_mappings",
    )
    doctor = models.ForeignKey(
        "doctors.Doctor",
        on_delete=models.CASCADE,
        related_name="patient_mappings",
    )
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-assigned_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["patient", "doctor"],
                name="unique_patient_doctor_mapping",
            )
        ]
        indexes = [
            models.Index(
                fields=["patient", "assigned_at"],
                name="mapping_patient_assigned_idx",
            ),
        ]

    def __str__(self) -> str:
        return f"Patient #{self.patient_id} -> Doctor #{self.doctor_id}"
