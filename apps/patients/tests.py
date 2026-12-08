from datetime import date, timedelta

import pytest
from django.urls import reverse
from rest_framework import status

from apps.patients.models import Patient
from common.permissions import IsOwner


@pytest.mark.django_db
class TestPatientAPIs:
    def _patient_payload(self, **overrides):
        data = {
            "name": "Jane Doe",
            "date_of_birth": "1992-05-14",
            "gender": "female",
            "phone": "+1-555-234-5678",
            "address": "123 Wellness Ave, Boston, MA",
            "medical_history": "Seasonal allergies",
        }
        data.update(overrides)
        return data

    def test_create_patient_assigns_owner_and_ignores_spoofed_created_by(
        self, auth_client_one, user_one, user_two
    ):
        url = reverse("patients:patient-list")
        payload = self._patient_payload(created_by=user_two.id, gender="Female")
        response = auth_client_one.post(url, payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["created_by"] == user_one.id
        assert response.data["gender"] == "female"

        patient = Patient.objects.get(pk=response.data["id"])
        assert patient.created_by_id == user_one.id

    def test_list_owned_patients_is_isolated_and_paginated(
        self, auth_client_one, user_one, user_two
    ):
        Patient.objects.create(created_by=user_one, **self._patient_payload(name="Owned One"))
        Patient.objects.create(created_by=user_one, **self._patient_payload(name="Owned Two"))
        Patient.objects.create(created_by=user_two, **self._patient_payload(name="Other User"))

        response = auth_client_one.get(reverse("patients:patient-list"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 2
        names = {item["name"] for item in response.data["results"]}
        assert names == {"Owned One", "Owned Two"}

    def test_retrieve_update_delete_owned_patient(self, auth_client_one, user_one, user_two):
        patient = Patient.objects.create(created_by=user_one, **self._patient_payload())
        detail_url = reverse("patients:patient-detail", kwargs={"pk": patient.id})

        get_resp = auth_client_one.get(detail_url)
        assert get_resp.status_code == status.HTTP_200_OK
        assert get_resp.data["name"] == "Jane Doe"

        put_resp = auth_client_one.put(
            detail_url,
            self._patient_payload(name="Jane Updated", created_by=user_two.id),
            format="json",
        )
        assert put_resp.status_code == status.HTTP_200_OK
        patient.refresh_from_db()
        assert patient.name == "Jane Updated"
        assert patient.created_by_id == user_one.id

        patch_resp = auth_client_one.patch(
            detail_url,
            {"medical_history": "Updated asthma note", "created_by": user_two.id},
            format="json",
        )
        assert patch_resp.status_code == status.HTTP_200_OK
        patient.refresh_from_db()
        assert patient.medical_history == "Updated asthma note"
        assert patient.created_by_id == user_one.id

        del_resp = auth_client_one.delete(detail_url)
        assert del_resp.status_code == status.HTTP_204_NO_CONTENT
        assert not Patient.objects.filter(pk=patient.id).exists()

    def test_prevent_access_to_another_users_patient(self, auth_client_two, user_one, user_two):
        patient = Patient.objects.create(created_by=user_one, **self._patient_payload())
        detail_url = reverse("patients:patient-detail", kwargs={"pk": patient.id})

        assert auth_client_two.get(detail_url).status_code == status.HTTP_404_NOT_FOUND
        assert (
            auth_client_two.put(detail_url, self._patient_payload(), format="json").status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert (
            auth_client_two.patch(detail_url, {"name": "Hijack"}, format="json").status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert auth_client_two.delete(detail_url).status_code == status.HTTP_404_NOT_FOUND
        assert Patient.objects.filter(pk=patient.id).exists()

        # Direct permission check verifies 403-level object authorization guard
        perm = IsOwner()

        class DummyRequest:
            user = user_two

        assert perm.has_object_permission(DummyRequest(), None, patient) is False

    @pytest.mark.parametrize(
        "bad_overrides,expected_field",
        [
            ({"date_of_birth": (date.today() + timedelta(days=1)).isoformat()}, "date_of_birth"),
            ({"date_of_birth": "1800-01-01"}, "date_of_birth"),
            ({"phone": "not-a-phone"}, "phone"),
            ({"phone": "12345"}, "phone"),
            ({"phone": "12345678901234567"}, "phone"),
            ({"gender": "unknown_value"}, "gender"),
            ({"name": "   "}, "name"),
            ({"address": "   "}, "address"),
        ],
    )
    def test_invalid_patient_data_rejected(self, auth_client_one, bad_overrides, expected_field):
        url = reverse("patients:patient-list")
        response = auth_client_one.post(
            url,
            self._patient_payload(**bad_overrides),
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert expected_field in response.data["details"]

    def test_patient_list_query_count_bounded(
        self, auth_client_one, user_one, django_assert_num_queries
    ):
        for idx in range(5):
            Patient.objects.create(
                created_by=user_one,
                **self._patient_payload(name=f"Patient {idx}"),
            )

        with django_assert_num_queries(3):
            response = auth_client_one.get(reverse("patients:patient-list"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["count"] == 5
