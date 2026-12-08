from django.contrib import admin

from apps.patients.models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "gender", "date_of_birth", "phone", "created_by", "created_at")
    list_filter = ("gender", "created_at")
    search_fields = ("name", "phone", "created_by__email")
    raw_id_fields = ("created_by",)
    readonly_fields = ("created_at", "updated_at")
