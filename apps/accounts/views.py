from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.accounts.serializers import (
    CustomTokenObtainPairSerializer,
    UserRegistrationSerializer,
)


@extend_schema(
    tags=["Authentication"],
    summary="Register a new user",
    description="Creates a new user account with email, name, and a validated password.",
    examples=[
        OpenApiExample(
            "Registration Example",
            value={
                "name": "John Smith",
                "email": "john@example.com",
                "password": "SecurePassword@123",
            },
            request_only=True,
        )
    ],
    responses={
        status.HTTP_201_CREATED: UserRegistrationSerializer,
        status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Validation error."),
        status.HTTP_429_TOO_MANY_REQUESTS: OpenApiResponse(description="Rate limit exceeded."),
    },
)
class RegisterView(generics.CreateAPIView):
    """Public endpoint to register a new user account."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
    serializer_class = UserRegistrationSerializer


@extend_schema(
    tags=["Authentication"],
    summary="Login and obtain JWT tokens",
    description="Authenticates a user by email and password and returns access and refresh tokens.",
    examples=[
        OpenApiExample(
            "Login Example",
            value={
                "email": "john@example.com",
                "password": "SecurePassword@123",
            },
            request_only=True,
        )
    ],
    responses={
        status.HTTP_200_OK: OpenApiResponse(description="JWT access and refresh tokens returned."),
        status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Missing required fields."),
        status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Invalid credentials."),
        status.HTTP_429_TOO_MANY_REQUESTS: OpenApiResponse(description="Rate limit exceeded."),
    },
)
class CustomTokenObtainPairView(TokenObtainPairView):
    """Public endpoint to obtain JWT access and refresh tokens."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
    serializer_class = CustomTokenObtainPairSerializer


@extend_schema(
    tags=["Authentication"],
    summary="Refresh JWT access token",
    description="Exchanges a valid refresh token for a new access token.",
    responses={
        status.HTTP_200_OK: OpenApiResponse(description="New access token returned."),
        status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Missing refresh token."),
        status.HTTP_401_UNAUTHORIZED: OpenApiResponse(
            description="Invalid or expired refresh token."
        ),
        status.HTTP_429_TOO_MANY_REQUESTS: OpenApiResponse(description="Rate limit exceeded."),
    },
)
class CustomTokenRefreshView(TokenRefreshView):
    """Public endpoint to refresh an expired JWT access token."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"
