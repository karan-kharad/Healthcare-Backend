from django.urls import path

from apps.mappings.views import (
    MappingByPatientView,
    MappingDetailView,
    MappingListCreateView,
)

app_name = "mappings"

urlpatterns = [
    path("", MappingListCreateView.as_view(), name="mapping-list-create"),
    path("patient/<int:patient_id>/", MappingByPatientView.as_view(), name="mapping-by-patient"),
    path("<int:id>/", MappingDetailView.as_view(), name="mapping-detail"),
]
