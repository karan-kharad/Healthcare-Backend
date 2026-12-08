from django.contrib import admin

from apps.doctors.models import Doctor


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "name",
        "email",
        "specialization",
        "experience_years",
        "hospital",
        "created_by",
        "created_at",
    )
    list_filter = ("specialization", "created_at")
    search_fields = ("name", "email", "specialization", "hospital")
    raw_id_fields = ("created_by",)
    readonly_fields = ("created_at", "updated_at")
