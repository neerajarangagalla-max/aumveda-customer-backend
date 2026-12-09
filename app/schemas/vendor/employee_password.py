
"""
AUMVEDA Vendor Backend
Employee Password Management Schemas

The Vendor Owner chooses a new employee password.

The password is never stored in application tables
or returned in API responses.

Supabase Auth enforces its configured password policy.
"""

from pydantic import (
    BaseModel,
    Field,
    SecretStr,
    field_validator,
)

from app.core.password_policy import validate_password


class VendorEmployeePasswordResetRequest(BaseModel):
    new_password: SecretStr = Field(
        ...,
        description=(
            "New password selected by the Vendor Owner. "
            "Must contain at least 8 characters, an uppercase "
            "letter, a number, and a special character."
        ),
    )

    @field_validator("new_password")
    @classmethod
    def enforce_password_policy(
        cls,
        value: SecretStr,
    ) -> SecretStr:
        validate_password(value.get_secret_value())
        return value


class VendorEmployeePasswordResetResponse(BaseModel):
    status: str

    message: str

    user_id: str

    password_updated: bool
