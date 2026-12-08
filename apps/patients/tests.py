from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.urls import reverse
from rest_framework import status

from apps.patients.models import Patient
from common.permissions import IsOwner
from common.validators import validate_phone_number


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
        assert "Jane Doe" in str(patient)

    def test_list_search_filter_and_pagination_isolation(self, auth_client_one, user_one, user_two):
        for idx in range(3):
            Patient.objects.create(
                created_by=user_one,
                **self._patient_payload(name=f"Alice Patient {idx}"),
            )
        for idx in range(5):
            Patient.objects.create(
                created_by=user_two,
                **self._patient_payload(
                    name=f"Bob SecretTarget {idx}",
                    phone=f"+1-555-999-000{idx}",
                ),
            )

        list_url = reverse("patients:patient-list")

        page1 = auth_client_one.get(list_url, {"page": 1, "page_size": 2})
        assert page1.status_code == status.HTTP_200_OK
        assert page1.data["count"] == 3
        assert len(page1.data["results"]) == 2
        assert all(item["created_by"] == user_one.id for item in page1.data["results"])

        page2 = auth_client_one.get(list_url, {"page": 2, "page_size": 2})
        assert page2.status_code == status.HTTP_200_OK
        assert page2.data["count"] == 3
        assert len(page2.data["results"]) == 1

        # User one cannot discover user two's patients through search
        search_resp = auth_client_one.get(list_url, {"search": "SecretTarget"})
        assert search_resp.status_code == status.HTTP_200_OK
        assert search_resp.data["count"] == 0
        assert search_resp.data["results"] == []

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

    def test_phone_validator_rejects_non_string(self):
        with pytest.raises(DjangoValidationError, match="must be a string"):
            validate_phone_number(1234567890)  # type: ignore[arg-type]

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
