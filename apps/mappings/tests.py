from datetime import date
from unittest.mock import patch

import pytest
from django.db import IntegrityError
from django.urls import reverse
from rest_framework import status

from apps.doctors.models import Doctor
from apps.mappings.models import PatientDoctorMapping
from apps.mappings.serializers import OwnedPatientPrimaryKeyRelatedField
from apps.patients.models import Patient


@pytest.mark.django_db
class TestPatientDoctorMappingAPIs:
    @pytest.fixture
    def patient_one(self, user_one):
        return Patient.objects.create(
            created_by=user_one,
            name="Alice Patient",
            date_of_birth=date(1990, 3, 15),
            gender=Patient.Gender.FEMALE,
            phone="+1-555-111-2222",
            address="100 Oak St",
            medical_history="None",
        )

    @pytest.fixture
    def patient_two(self, user_two):
        return Patient.objects.create(
            created_by=user_two,
            name="Bob Patient",
            date_of_birth=date(1985, 8, 20),
            gender=Patient.Gender.MALE,
            phone="+1-555-333-4444",
            address="200 Pine St",
            medical_history="Hypertension",
        )

    @pytest.fixture
    def doctor_one(self, user_one):
        return Doctor.objects.create(
            created_by=user_one,
            name="Dr. Strange",
            email="strange@hospital.org",
            phone="+1-555-777-8888",
            specialization="Neurosurgery",
            experience_years=12,
            hospital="Metro General",
        )

    @pytest.fixture
    def doctor_two(self, user_two):
        return Doctor.objects.create(
            created_by=user_two,
            name="Dr. Watson",
            email="watson@hospital.org",
            phone="+1-555-999-0000",
            specialization="Internal Medicine",
            experience_years=10,
            hospital="London Clinic",
        )

    def test_assign_multiple_doctors_and_retrieve_relationships(
        self, auth_client_one, patient_one, doctor_one, doctor_two
    ):
        list_create_url = reverse("mappings:mapping-list-create")

        r1 = auth_client_one.post(
            list_create_url,
            {"patient": patient_one.id, "doctor": doctor_one.id},
            format="json",
        )
        r2 = auth_client_one.post(
            list_create_url,
            {"patient": patient_one.id, "doctor": doctor_two.id},
            format="json",
        )
        assert r1.status_code == status.HTTP_201_CREATED
        assert r2.status_code == status.HTTP_201_CREATED

        list_resp = auth_client_one.get(list_create_url)
        assert list_resp.status_code == status.HTTP_200_OK
        assert list_resp.data["count"] == 2

        detail_resp = auth_client_one.get(
            reverse("mappings:mapping-detail", kwargs={"id": patient_one.id})
        )
        assert detail_resp.status_code == status.HTTP_200_OK
        assert detail_resp.data["patient"]["id"] == patient_one.id
        assert detail_resp.data["count"] == 2
        doc_ids = {item["doctor"]["id"] for item in detail_resp.data["doctors"]}
        assert doc_ids == {doctor_one.id, doctor_two.id}

        explicit_resp = auth_client_one.get(
            reverse("mappings:mapping-by-patient", kwargs={"patient_id": patient_one.id})
        )
        assert explicit_resp.status_code == status.HTTP_200_OK
        assert explicit_resp.data == detail_resp.data

    def test_one_doctor_can_be_assigned_to_multiple_patients(
        self, auth_client_one, auth_client_two, patient_one, patient_two, doctor_one
    ):
        url = reverse("mappings:mapping-list-create")
        r1 = auth_client_one.post(
            url, {"patient": patient_one.id, "doctor": doctor_one.id}, format="json"
        )
        r2 = auth_client_two.post(
            url, {"patient": patient_two.id, "doctor": doctor_one.id}, format="json"
        )
        assert r1.status_code == status.HTTP_201_CREATED
        assert r2.status_code == status.HTTP_201_CREATED

    def test_prevent_duplicate_mapping_api_and_db_constraint(
        self, auth_client_one, patient_one, doctor_one
    ):
        url = reverse("mappings:mapping-list-create")
        first = auth_client_one.post(
            url, {"patient": patient_one.id, "doctor": doctor_one.id}, format="json"
        )
        assert first.status_code == status.HTTP_201_CREATED

        duplicate = auth_client_one.post(
            url, {"patient": patient_one.id, "doctor": doctor_one.id}, format="json"
        )
        assert duplicate.status_code == status.HTTP_400_BAD_REQUEST
        assert duplicate.data["success"] is False

        with pytest.raises(IntegrityError):
            PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_one)

    def test_concurrent_duplicate_mapping_integrity_error_handled_and_rolled_back(
        self, auth_client_one, patient_one, doctor_one
    ):
        url = reverse("mappings:mapping-list-create")

        class FakePGError(Exception):
            sqlstate = "23505"

        db_exc = IntegrityError("unique_patient_doctor_mapping")
        db_exc.__cause__ = FakePGError()

        with patch.object(PatientDoctorMapping.objects, "create", side_effect=db_exc):
            response = auth_client_one.post(
                url,
                {"patient": patient_one.id, "doctor": doctor_one.id},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["success"] is False
        assert response.data["error"] == "Duplicate resource conflict."
        assert (
            PatientDoctorMapping.objects.filter(patient=patient_one, doctor=doctor_one).count() == 0
        )

    def test_reject_invalid_patient_or_doctor_ids(self, auth_client_one, patient_one, doctor_one):
        url = reverse("mappings:mapping-list-create")

        bad_patient = auth_client_one.post(
            url, {"patient": 999999, "doctor": doctor_one.id}, format="json"
        )
        assert bad_patient.status_code == status.HTTP_400_BAD_REQUEST
        assert "patient" in bad_patient.data["details"]

        bad_doctor = auth_client_one.post(
            url, {"patient": patient_one.id, "doctor": 999999}, format="json"
        )
        assert bad_doctor.status_code == status.HTTP_400_BAD_REQUEST
        assert "doctor" in bad_doctor.data["details"]

    def test_remove_mapping_and_method_not_allowed_on_detail(
        self, auth_client_one, patient_one, doctor_one
    ):
        mapping = PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_one)
        assert "Patient #" in str(mapping)
        detail_url = reverse("mappings:mapping-detail", kwargs={"id": mapping.id})

        put_resp = auth_client_one.put(detail_url, {}, format="json")
        assert put_resp.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

        del_resp = auth_client_one.delete(detail_url)
        assert del_resp.status_code == status.HTTP_204_NO_CONTENT
        assert not PatientDoctorMapping.objects.filter(pk=mapping.id).exists()

    def test_prevent_access_and_consistent_error_for_inaccessible_patient(
        self, auth_client_one, auth_client_two, patient_one, patient_two, doctor_one
    ):
        mapping_one = PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_one)
        PatientDoctorMapping.objects.create(patient=patient_two, doctor=doctor_one)

        list_create_url = reverse("mappings:mapping-list-create")

        # User two cannot assign doctor to user one's patient, and receives the exact same
        # 400 validation shape as a nonexistent patient ID to prevent existence probing.
        unowned_resp = auth_client_two.post(
            list_create_url,
            {"patient": patient_one.id, "doctor": doctor_one.id},
            format="json",
        )
        nonexistent_resp = auth_client_two.post(
            list_create_url,
            {"patient": 999999, "doctor": doctor_one.id},
            format="json",
        )
        assert unowned_resp.status_code == status.HTTP_400_BAD_REQUEST
        assert nonexistent_resp.status_code == status.HTTP_400_BAD_REQUEST
        assert set(unowned_resp.data.keys()) == set(nonexistent_resp.data.keys())
        assert "patient" in unowned_resp.data["details"]
        assert "patient" in nonexistent_resp.data["details"]
        assert unowned_resp.data["error"] == nonexistent_resp.data["error"]
        assert "does not exist" in str(unowned_resp.data["details"]["patient"][0])
        assert "does not exist" in str(nonexistent_resp.data["details"]["patient"][0])

        # Unauthenticated field lookup returns empty queryset
        field = OwnedPatientPrimaryKeyRelatedField()
        assert field.get_queryset().count() == 0

        # User two listing only sees their own mapping
        list_resp = auth_client_two.get(list_create_url)
        assert list_resp.status_code == status.HTTP_200_OK
        assert list_resp.data["count"] == 1
        assert list_resp.data["results"][0]["patient"] == patient_two.id

        # User two cannot retrieve or delete user one's mapping/patient relationships
        assert (
            auth_client_two.get(
                reverse("mappings:mapping-detail", kwargs={"id": patient_one.id})
            ).status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert (
            auth_client_two.get(
                reverse("mappings:mapping-by-patient", kwargs={"patient_id": patient_one.id})
            ).status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert (
            auth_client_two.delete(
                reverse("mappings:mapping-detail", kwargs={"id": mapping_one.id})
            ).status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert PatientDoctorMapping.objects.filter(pk=mapping_one.id).exists()

    def test_cascade_deletion_behavior(self, patient_one, patient_two, doctor_one, doctor_two):
        PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_one)
        PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_two)
        PatientDoctorMapping.objects.create(patient=patient_two, doctor=doctor_one)

        # Deleting patient deletes its mappings but keeps doctors
        patient_one.delete()
        assert PatientDoctorMapping.objects.filter(patient_id=patient_one.id).count() == 0
        assert Doctor.objects.filter(pk=doctor_one.id).exists()
        assert Doctor.objects.filter(pk=doctor_two.id).exists()
        assert PatientDoctorMapping.objects.filter(patient=patient_two, doctor=doctor_one).exists()

        # Deleting doctor deletes its remaining mappings but keeps patient_two
        doctor_one.delete()
        assert PatientDoctorMapping.objects.filter(doctor_id=doctor_one.id).count() == 0
        assert Patient.objects.filter(pk=patient_two.id).exists()

    def test_mapping_endpoints_avoid_n_plus_one_queries(
        self, auth_client_one, patient_one, doctor_one, doctor_two, django_assert_num_queries
    ):
        PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_one)
        PatientDoctorMapping.objects.create(patient=patient_one, doctor=doctor_two)

        with django_assert_num_queries(3):
            list_resp = auth_client_one.get(reverse("mappings:mapping-list-create"))
        assert list_resp.status_code == status.HTTP_200_OK

        with django_assert_num_queries(3):
            detail_resp = auth_client_one.get(
                reverse("mappings:mapping-detail", kwargs={"id": patient_one.id})
            )
        assert detail_resp.status_code == status.HTTP_200_OK
