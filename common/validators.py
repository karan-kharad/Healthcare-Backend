import datetime
import re

from django.core.exceptions import ValidationError
from django.utils import timezone

PHONE_CHARACTER_PATTERN = re.compile(r"^\+?[0-9\s\-\(\)]+$")


def validate_phone_number(value: str) -> str:
    """
    Validate a phone number string using E.164 digit-length bounds (7 to 15 digits)
    while permitting common formatting characters (`+`, spaces, hyphens, parentheses).
    """
    if not isinstance(value, str):
        raise ValidationError("Phone number must be a string.")

    cleaned = value.strip()
    if not cleaned or not PHONE_CHARACTER_PATTERN.match(cleaned):
        raise ValidationError(
            "Enter a valid phone number containing digits and optional +, "
            "spaces, hyphens, or parentheses."
        )

    digits = re.sub(r"\D", "", cleaned)
    if not (7 <= len(digits) <= 15):
        raise ValidationError("Phone number must contain between 7 and 15 digits.")

    return cleaned


def validate_date_of_birth(value: datetime.date) -> datetime.date:
    """Reject future dates of birth and unrealistically distant dates (> 150 years ago)."""
    today = timezone.localdate()
    if value > today:
        raise ValidationError("Date of birth cannot be in the future.")
    if value.year < today.year - 150:
        raise ValidationError("Date of birth is outside a realistic human age range.")
    return value
