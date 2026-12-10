
import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.config import settings
from app.core.password_policy import validate_password
from app.core.supabase import supabase_admin, supabase_auth

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/auth",
    tags=["Admin Authentication"],
)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    access_token: str = Field(..., min_length=1)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def enforce_password_policy(cls, value: str) -> str:
        return validate_password(value)



@router.post("/forgot-password")
async def forgot_password(payload: ForgotPasswordRequest):
    email = str(payload.email).strip().lower()

    if not settings.admin_reset_url:
        logger.error("ADMIN_RESET_URL is not configured")
        raise HTTPException(
            status_code=500,
            detail="Admin password reset is not configured.",
        )

    generic_response = {
        "status": "success",
        "message": (
            "If an active administrator account exists with this email, "
            "a password reset link has been sent."
        ),
    }

    try:
        # Fetch existing profiles without relying on a profiles.email column.
        result = (
            supabase_admin.table("profiles")
            .select("id, role, is_active")
            .eq("role", "admin")
            .execute()
        )

        profiles = result.data or []

        for profile in profiles:
            if profile.get("is_active") is False:
                continue

            try:
                auth_user = supabase_admin.auth.admin.get_user_by_id(
                    str(profile["id"])
                )

                user = getattr(auth_user, "user", None)

                if (
                    user
                    and (user.email or "").strip().lower() == email
                ):
                    supabase_auth.auth.reset_password_for_email(
                        email,
                        {
                            "redirect_to": settings.admin_reset_url,
                        },
                    )
                    break

            except Exception:
                logger.exception(
                    "Unable to verify an administrator account"
                )

        return generic_response

    except Exception:
        logger.exception("Admin password recovery request failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to process the password reset request.",
        )


@router.post("/reset-password")
async def reset_password(payload: ResetPasswordRequest):
    try:
        auth_response = supabase_auth.auth.get_user(
            payload.access_token
        )

        user = auth_response.user if auth_response else None

        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired password reset link.",
            )

        profile_response = (
            supabase_admin.table("profiles")
            .select("id, role, is_active")
            .eq("id", str(user.id))
            .maybe_single()
            .execute()
        )

        profile = profile_response.data

        if (
            not profile
            or profile.get("role") != "admin"
            or profile.get("is_active") is False
        ):
            raise HTTPException(
                status_code=403,
                detail="This account is not authorized for admin recovery.",
            )

        supabase_admin.auth.admin.update_user_by_id(
            str(user.id),
            {"password": payload.password},
        )

        return {
            "status": "success",
            "message": "Password updated successfully.",
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("Admin password reset failed")
        raise HTTPException(
            status_code=400,
            detail="Unable to reset password. The link may have expired.",
        )
