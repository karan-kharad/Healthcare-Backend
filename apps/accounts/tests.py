from datetime import timedelta
from unittest.mock import patch

import jwt
import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError
from django.test import RequestFactory
from django.urls import reverse
from rest_framework import status
from rest_framework.throttling import ScopedRateThrottle

from common.exceptions import custom_page_not_found_view, custom_server_error_view

User = get_user_model()


@pytest.mark.django_db
class TestUserManagerAndModel:
    def test_create_user_normalizes_email_and_hashes_password(self):
        raw_password = "StrongPassword@123"
        user = User.objects.create_user(
            email="  Test.User@Example.COM ",
            name="Test User",
            password=raw_password,
        )
        assert user.email == "test.user@example.com"
        assert user.password != raw_password
        assert user.check_password(raw_password)
        assert user.is_staff is False
        assert user.is_superuser is False

    def test_create_user_requires_email(self):
        with pytest.raises(ValueError, match="Email address is required"):
            User.objects.create_user(email="", name="No Email", password="StrongPassword@123")

    def test_create_superuser_requires_flags_and_password(self):
        admin = User.objects.create_superuser(
            email="root@example.com",
            name="Root Admin",
            password="RootPassword@123",
        )
        assert admin.is_staff is True
        assert admin.is_superuser is True

        with pytest.raises(ValueError, match="is_staff=True"):
            User.objects.create_superuser(
                email="bad1@example.com",
                password="RootPassword@123",
                is_staff=False,
            )

        with pytest.raises(ValueError, match="is_superuser=True"):
            User.objects.create_superuser(
                email="bad2@example.com",
                password="RootPassword@123",
                is_superuser=False,
            )

        with pytest.raises(ValueError, match="must have a password"):
            User.objects.create_superuser(email="bad3@example.com", password="")


@pytest.mark.django_db
class TestAuthenticationAPIs:
    def test_register_success_does_not_expose_password(self, api_client):
        url = reverse("accounts:register")
        payload = {
            "name": "John Smith",
            "email": "John.Smith@Example.COM",
            "password": "SecurePassword@123",
        }
        response = api_client.post(url, payload, format="json")

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["email"] == "john.smith@example.com"
        assert response.data["name"] == "John Smith"
        assert "password" not in response.data

        user = User.objects.get(email="john.smith@example.com")
        assert user.password != payload["password"]
        assert user.check_password(payload["password"])

    def test_register_duplicate_email_case_insensitive_rejected(self, api_client, user_one):
        url = reverse("accounts:register")
        response = api_client.post(
            url,
            {
                "name": "Duplicate User",
                "email": user_one.email.upper(),
                "password": "SecurePassword@123",
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["success"] is False

    def test_register_handles_concurrent_integrity_error_cleanly(self, api_client):
        url = reverse("accounts:register")
        with patch.object(User.objects, "create_user", side_effect=IntegrityError("duplicate")):
            response = api_client.post(
                url,
                {
                    "name": "Race User",
                    "email": "race@example.com",
                    "password": "SecurePassword@123",
                },
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["success"] is False
        assert "IntegrityError" not in str(response.data)

    def test_register_invalid_email_rejected(self, api_client):
        url = reverse("accounts:register")
        response = api_client.post(
            url,
            {
                "name": "John Smith",
                "email": "not-an-email",
                "password": "SecurePassword@123",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "email" in response.data["details"]

    @pytest.mark.parametrize(
        "weak_password",
        [
            "short",
            "123456789",
            "password123",
            "johnsmith123",
        ],
    )
    def test_register_weak_password_rejected(self, api_client, weak_password):
        url = reverse("accounts:register")
        response = api_client.post(
            url,
            {
                "name": "John Smith",
                "email": "johnsmith@example.com",
                "password": weak_password,
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "password" in response.data["details"]

    def test_register_missing_required_fields_rejected(self, api_client):
        url = reverse("accounts:register")
        response = api_client.post(url, {"email": "onlyemail@example.com"}, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_success_returns_jwt_tokens_without_sensitive_claims(self, api_client, user_one):
        url = reverse("accounts:login")
        response = api_client.post(
            url,
            {"email": "ALICE@EXAMPLE.COM", "password": "StrongPassword@123"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert "refresh" in response.data

        decoded = jwt.decode(
            response.data["access"],
            settings.SECRET_KEY,
            algorithms=["HS256"],
        )
        assert str(decoded["user_id"]) == str(user_one.id)
        assert "password" not in decoded
        assert "email" not in decoded
        assert "medical_history" not in decoded
        assert settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"] == timedelta(minutes=15)
        assert settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"] == timedelta(days=7)

    def test_login_invalid_credentials_and_inactive_user_rejected(self, api_client, user_one):
        url = reverse("accounts:login")
        bad_pw = api_client.post(
            url,
            {"email": user_one.email, "password": "WrongPassword@999"},
            format="json",
        )
        assert bad_pw.status_code == status.HTTP_401_UNAUTHORIZED

        user_one.is_active = False
        user_one.save(update_fields=["is_active"])
        inactive_resp = api_client.post(
            url,
            {"email": user_one.email, "password": "StrongPassword@123"},
            format="json",
        )
        assert inactive_resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_token_validation(self, api_client, user_one):
        login_resp = api_client.post(
            reverse("accounts:login"),
            {"email": user_one.email, "password": "StrongPassword@123"},
            format="json",
        )
        refresh_url = reverse("accounts:token-refresh")

        ok_resp = api_client.post(
            refresh_url,
            {"refresh": login_resp.data["refresh"]},
            format="json",
        )
        assert ok_resp.status_code == status.HTTP_200_OK
        assert "access" in ok_resp.data

        invalid_resp = api_client.post(
            refresh_url,
            {"refresh": "invalid.jwt.token"},
            format="json",
        )
        assert invalid_resp.status_code == status.HTTP_401_UNAUTHORIZED

        wrong_type_resp = api_client.post(
            refresh_url,
            {"refresh": login_resp.data["access"]},
            format="json",
        )
        assert wrong_type_resp.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.parametrize(
        "endpoint_name",
        [
            "patients:patient-list",
            "doctors:doctor-list",
            "mappings:mapping-list-create",
        ],
    )
    def test_protected_endpoints_require_authentication(self, api_client, endpoint_name):
        response = api_client.get(reverse(endpoint_name))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.data["success"] is False

    def test_public_docs_and_health_endpoints_accessible(self, api_client):
        assert api_client.get(reverse("health-check")).status_code == status.HTTP_200_OK
        assert api_client.get(reverse("schema")).status_code == status.HTTP_200_OK
        assert api_client.get(reverse("swagger-ui")).status_code == status.HTTP_200_OK
        assert api_client.get(reverse("redoc")).status_code == status.HTTP_200_OK

    def test_throttling_returns_429_when_limit_exceeded(self, api_client, settings):
        cache.clear()
        url = reverse("accounts:login")
        with patch.dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], {"auth": "2/minute"}):
            # ScopedRateThrottle caches rate at class/instance init, so patch get_rate safely
            with patch.object(ScopedRateThrottle, "get_rate", return_value="2/minute"):
                r1 = api_client.post(url, {"email": "a@b.com", "password": "bad"}, format="json")
                r2 = api_client.post(url, {"email": "a@b.com", "password": "bad"}, format="json")
                r3 = api_client.post(url, {"email": "a@b.com", "password": "bad"}, format="json")

        assert r1.status_code == status.HTTP_401_UNAUTHORIZED
        assert r2.status_code == status.HTTP_401_UNAUTHORIZED
        assert r3.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert r3.data["success"] is False

    def test_json_error_handlers_for_404_and_500(self):
        factory = RequestFactory()
        request = factory.get("/nonexistent/")

        resp_404 = custom_page_not_found_view(request)
        assert resp_404.status_code == status.HTTP_404_NOT_FOUND
        assert b'"success": false' in resp_404.content

        resp_500 = custom_server_error_view(request)
        assert resp_500.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert b'"success": false' in resp_500.content
