from datetime import timedelta
from unittest.mock import patch

import jwt
import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.management import call_command
from django.db import DatabaseError, IntegrityError
from django.test import RequestFactory
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import AccessToken

from common.exceptions import (
    custom_exception_handler,
    custom_page_not_found_view,
    custom_server_error_view,
)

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
        assert str(user) == "test.user@example.com"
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

    def test_register_and_login_preserve_password_whitespace(self, api_client):
        spaced_password = "  SpacedPass@123  "
        reg_resp = api_client.post(
            reverse("accounts:register"),
            {
                "name": "Whitespace User",
                "email": "whitespace@example.com",
                "password": spaced_password,
            },
            format="json",
        )
        assert reg_resp.status_code == status.HTTP_201_CREATED

        login_url = reverse("accounts:login")
        exact_login = api_client.post(
            login_url,
            {"email": "whitespace@example.com", "password": spaced_password},
            format="json",
        )
        assert exact_login.status_code == status.HTTP_200_OK
        assert "access" in exact_login.data

        trimmed_login = api_client.post(
            login_url,
            {"email": "whitespace@example.com", "password": spaced_password.strip()},
            format="json",
        )
        assert trimmed_login.status_code == status.HTTP_401_UNAUTHORIZED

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

        class FakePGError(Exception):
            sqlstate = "23505"

        db_exc = IntegrityError("duplicate key")
        db_exc.__cause__ = FakePGError()
        with patch.object(User.objects, "create_user", side_effect=db_exc):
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
        assert response.data["error"] == "Duplicate resource conflict."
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

        token = str(AccessToken.for_user(user_one))
        user_one.is_active = False
        user_one.save(update_fields=["is_active"])

        inactive_login = api_client.post(
            url,
            {"email": user_one.email, "password": "StrongPassword@123"},
            format="json",
        )
        assert inactive_login.status_code == status.HTTP_401_UNAUTHORIZED

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        inactive_api = api_client.get(reverse("patients:patient-list"))
        assert inactive_api.status_code == status.HTTP_401_UNAUTHORIZED

    def test_expired_access_token_rejected(self, api_client, user_one):
        token = AccessToken.for_user(user_one)
        token.set_exp(lifetime=-timedelta(minutes=1))
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = api_client.get(reverse("patients:patient-list"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert response.data["success"] is False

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
        health = api_client.get(reverse("health-check"))
        assert health.status_code == status.HTTP_200_OK
        assert health.data == {"status": "ok", "database": "ok"}

        assert api_client.get(reverse("schema")).status_code == status.HTTP_200_OK
        assert api_client.get(reverse("swagger-ui")).status_code == status.HTTP_200_OK
        assert api_client.get(reverse("redoc")).status_code == status.HTTP_200_OK

    def test_health_check_returns_503_when_postgres_unavailable(self, api_client):
        with patch("config.urls.connections") as mock_connections:
            mock_connections.__getitem__.return_value.cursor.side_effect = DatabaseError("down")
            response = api_client.get(reverse("health-check"))

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert response.data == {"status": "degraded", "database": "unavailable"}

    def test_migrations_consistent_no_pending_changes(self):
        call_command("makemigrations", check=True, dry_run=True)

    def test_throttling_returns_429_when_limit_exceeded(self, api_client, settings):
        cache.clear()
        url = reverse("accounts:login")
        with patch.dict(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"], {"auth": "2/minute"}):
            with patch.object(ScopedRateThrottle, "get_rate", return_value="2/minute"):
                r1 = api_client.post(url, {"email": "a@b.com", "password": "bad"}, format="json")
                r2 = api_client.post(url, {"email": "a@b.com", "password": "bad"}, format="json")
                r3 = api_client.post(url, {"email": "a@b.com", "password": "bad"}, format="json")

        assert r1.status_code == status.HTTP_401_UNAUTHORIZED
        assert r2.status_code == status.HTTP_401_UNAUTHORIZED
        assert r3.status_code == status.HTTP_429_TOO_MANY_REQUESTS
        assert r3.data["success"] is False

    def test_exception_handler_formats_errors_and_sqlstates_safely(self, settings):
        settings.DEBUG = False
        factory = RequestFactory()
        request = factory.get("/api/test/")
        ctx = {"request": request}

        # Django ValidationError conversion
        django_err = custom_exception_handler(DjangoValidationError(["Invalid value."]), ctx)
        assert django_err.status_code == status.HTTP_400_BAD_REQUEST
        assert django_err.data["success"] is False

        # Non-dict APIException (list/string detail)
        class StringAPIException(APIException):
            status_code = status.HTTP_400_BAD_REQUEST
            default_detail = "Plain failure."

        str_resp = custom_exception_handler(StringAPIException("Plain failure."), ctx)
        assert str_resp.status_code == status.HTTP_400_BAD_REQUEST

        class FakePGError(Exception):
            def __init__(self, sqlstate: str) -> None:
                self.sqlstate = sqlstate

        # Classified PostgreSQL IntegrityErrors
        for sqlstate, expected_title in [
            ("23505", "Duplicate resource conflict."),
            ("23503", "Invalid resource reference."),
            ("23502", "Missing required field."),
            ("23514", "Data constraint violation."),
        ]:
            err = IntegrityError("raw sql value secret")
            err.__cause__ = FakePGError(sqlstate)
            resp = custom_exception_handler(err, ctx)
            assert resp.status_code == status.HTTP_400_BAD_REQUEST
            assert resp.data["error"] == expected_title
            assert "secret" not in str(resp.data)

        # Unclassified IntegrityError returns 500 without leaking raw cause
        unknown_integrity = IntegrityError("internal schema detail")
        unknown_integrity.__cause__ = FakePGError("42P01")
        resp_500_db = custom_exception_handler(unknown_integrity, ctx)
        assert resp_500_db.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "internal schema detail" not in str(resp_500_db.data)

        # Unhandled exception returns 500 in non-DEBUG mode
        resp_500 = custom_exception_handler(RuntimeError("boom"), ctx)
        assert resp_500.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert "boom" not in str(resp_500.data)

    def test_json_error_handlers_for_404_and_500(self):
        factory = RequestFactory()
        request = factory.get("/nonexistent/")

        resp_404 = custom_page_not_found_view(request)
        assert resp_404.status_code == status.HTTP_404_NOT_FOUND
        assert b'"success": false' in resp_404.content

        resp_500 = custom_server_error_view(request)
        assert resp_500.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert b'"success": false' in resp_500.content
