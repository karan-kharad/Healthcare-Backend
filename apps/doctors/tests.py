from datetime import date

import pytest
from django.urls import reverse
from rest_framework import status

from apps.doctors.models import Doctor
from apps.mappings.models import PatientDoctorMapping
from apps.patients.models import Patient


@pytest.mark.django_db
class TestDoctorAPIs:
    def _doctor_payload(self, **overrides):
        data = {
            "name": "Dr. Gregory House",
            "email": "house@hospital.org",
            "phone": "+1-555-900-1111",
            "specialization": "Diagnostic Medicine",
            "experience_years": 15,
            "hospital": "Princeton-Plainsboro Teaching Hospital",
        }
        data.update(overrides)
        return data

    def test_create_doctor_sets_created_by_and_normalizes_email(
        self, auth_client_one, user_one, user_two
    ):
        url = reverse("doctors:doctor-list")
        response = auth_client_one.post(
            url,
            self._doctor_payload(email="  HOUSE@Hospital.ORG ", created_by=user_two.id),
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["email"] == "house@hospital.org"
        assert response.data["created_by"] == user_one.id

    def test_authenticated_users_can_list_search_filter_and_retrieve_doctors(
        self, auth_client_one, auth_client_two, user_one
    ):
        doc1 = Doctor.objects.create(
            created_by=user_one,
            **self._doctor_payload(
                name="Dr. Maya Lin",
                email="maya@hospital.org",
                specialization="Cardiology",
                hospital="Heart Institute",
            ),
        )
        Doctor.objects.create(
            created_by=user_one,
            **self._doctor_payload(
                name="Dr. Alan Grant",
                email="alan@hospital.org",
                specialization="Neurology",
                hospital="City General",
            ),
        )

        list_url = reverse("doctors:doctor-list")
        resp = auth_client_two.get(list_url)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["count"] == 2

        filtered = auth_client_two.get(list_url, {"specialization": "cardio"})
        assert filtered.status_code == status.HTTP_200_OK
        assert filtered.data["count"] == 1
        assert filtered.data["results"][0]["name"] == "Dr. Maya Lin"

        searched = auth_client_two.get(list_url, {"search": "City General"})
        assert searched.status_code == status.HTTP_200_OK
        assert searched.data["count"] == 1
        assert searched.data["results"][0]["name"] == "Dr. Alan Grant"

        detail = auth_client_two.get(reverse("doctors:doctor-detail", kwargs={"pk": doc1.id}))
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["name"] == "Dr. Maya Lin"

    def test_creator_and_admin_can_update_and_delete_doctor(
        self, auth_client_one, admin_client, user_one
    ):
        doctor = Doctor.objects.create(created_by=user_one, **self._doctor_payload())
        detail_url = reverse("doctors:doctor-detail", kwargs={"pk": doctor.id})

        patch_resp = auth_client_one.patch(
            detail_url,
            {"hospital": "Updated Medical Center"},
            format="json",
        )
        assert patch_resp.status_code == status.HTTP_200_OK
        assert patch_resp.data["hospital"] == "Updated Medical Center"

        put_resp = admin_client.put(
            detail_url,
            self._doctor_payload(experience_years=18),
            format="json",
        )
        assert put_resp.status_code == status.HTTP_200_OK
        assert put_resp.data["experience_years"] == 18

        del_resp = admin_client.delete(detail_url)
        assert del_resp.status_code == status.HTTP_204_NO_CONTENT
        assert not Doctor.objects.filter(pk=doctor.id).exists()

    def test_delete_doctor_with_multi_user_patient_mappings_cascades_safely(
        self, auth_client_one, user_one, user_two
    ):
        doctor = Doctor.objects.create(created_by=user_one, **self._doctor_payload())
        patient_one = Patient.objects.create(
            created_by=user_one,
            name="Alice Patient",
            date_of_birth=date(1990, 1, 1),
            gender=Patient.Gender.FEMALE,
            phone="+1-555-100-0001",
            address="100 Main St",
        )
        patient_two = Patient.objects.create(
            created_by=user_two,
            name="Bob Patient",
            date_of_birth=date(1988, 2, 2),
            gender=Patient.Gender.MALE,
            phone="+1-555-100-0002",
            address="200 Main St",
        )
        PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor)
        PatientDoctorMapping.objects.create(patient=patient_two, doctor=doctor)

        del_resp = auth_client_one.delete(
            reverse("doctors:doctor-detail", kwargs={"pk": doctor.id})
        )
        assert del_resp.status_code == status.HTTP_204_NO_CONTENT
        assert not Doctor.objects.filter(pk=doctor.id).exists()
        assert PatientDoctorMapping.objects.filter(doctor_id=doctor.id).count() == 0
        assert Patient.objects.filter(pk=patient_one.id).exists()
        assert Patient.objects.filter(pk=patient_two.id).exists()

    def test_non_creator_non_admin_cannot_modify_or_delete_doctor(self, auth_client_two, user_one):
        doctor = Doctor.objects.create(created_by=user_one, **self._doctor_payload())
        detail_url = reverse("doctors:doctor-detail", kwargs={"pk": doctor.id})

        assert (
            auth_client_two.put(detail_url, self._doctor_payload(), format="json").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert (
            auth_client_two.patch(detail_url, {"name": "Hijacked"}, format="json").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert auth_client_two.delete(detail_url).status_code == status.HTTP_403_FORBIDDEN
        assert Doctor.objects.filter(pk=doctor.id).exists()

    @pytest.mark.parametrize(
        "bad_overrides,expected_field",
        [
            ({"email": "bad-email"}, "email"),
            ({"phone": "abc123"}, "phone"),
            ({"experience_years": -1}, "experience_years"),
            ({"experience_years": 81}, "experience_years"),
            ({"name": "  "}, "name"),
            ({"specialization": ""}, "specialization"),
            ({"hospital": "   "}, "hospital"),
        ],
    )
    def test_invalid_doctor_data_rejected(self, auth_client_one, bad_overrides, expected_field):
        response = auth_client_one.post(
            reverse("doctors:doctor-list"),
            self._doctor_payload(**bad_overrides),
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert expected_field in response.data["details"]

    def test_duplicate_doctor_email_rejected(self, auth_client_one, user_one):
        Doctor.objects.create(created_by=user_one, **self._doctor_payload())
        response = auth_client_one.post(
            reverse("doctors:doctor-list"),
            self._doctor_payload(email="HOUSE@HOSPITAL.ORG"),
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "email" in response.data["details"]

    def test_doctor_list_query_count_bounded(
        self, auth_client_one, user_one, django_assert_num_queries
    ):
        for idx in range(5):
            Doctor.objects.create(
                created_by=user_one,
                **self._doctor_payload(
                    name=f"Dr. Test {idx}",
                    email=f"doc{idx}@hospital.org",
                ),
            )

        with django_assert_num_queries(3):
            response = auth_client_one.get(reverse("doctors:doctor-list"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 5
