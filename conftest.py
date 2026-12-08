import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()


@pytest.fixture(autouse=True)
def _configure_test_settings(settings):
    """Ensure test HTTP requests work over HTTP without SSL redirect."""
    settings.SECURE_SSL_REDIRECT = False


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def user_one(db):
    return User.objects.create_user(
        email="alice@example.com",
        name="Alice Carter",
        password="StrongPassword@123",
    )


@pytest.fixture
def user_two(db):
    return User.objects.create_user(
        email="bob@example.com",
        name="Bob Martin",
        password="StrongPassword@456",
    )


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        email="admin@example.com",
        name="System Admin",
        password="AdminPassword@789",
    )


def _authenticated_client(user) -> APIClient:
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}")
    return client


@pytest.fixture
def auth_client_one(user_one) -> APIClient:
    return _authenticated_client(user_one)


@pytest.fixture
def auth_client_two(user_two) -> APIClient:
    return _authenticated_client(user_two)


@pytest.fixture
def admin_client(admin_user) -> APIClient:
    return _authenticated_client(admin_user)
