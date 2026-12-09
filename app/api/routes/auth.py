import logging
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, EmailStr, Field, field_validator
from app.core.security import get_current_user
from app.core.password_policy import validate_password
from app.services.customer.auth_service import (
    get_profile as load_profile,
    login,
    refresh,
    register,
    request_password_reset,
    reset_password as update_password,
)

router = APIRouter(
        prefix="/auth",
        tags=["Authentication"],
    )

logger = logging.getLogger(__name__)


class RegisterRequest(BaseModel):
        name: str = Field(..., min_length=1, max_length=255)
        email: EmailStr
        password: str = Field(..., min_length=8)

        @field_validator("password")
        @classmethod
        def enforce_password_policy(cls, value: str) -> str:
            return validate_password(value)


class LoginRequest(BaseModel):
        email: EmailStr
        password: str


class RefreshSessionRequest(BaseModel):
        refresh_token: str


class ForgotPasswordRequest(BaseModel):
        email: EmailStr


class ResetPasswordRequest(BaseModel):
        access_token: str
        password: str = Field(..., min_length=8)

        @field_validator("password")
        @classmethod
        def enforce_password_policy(cls, value: str) -> str:
            return validate_password(value)


@router.post("/register")
async def register_user(payload: RegisterRequest):

        try:
            full_name = payload.name.strip()
            if not full_name:
                raise HTTPException(
                    status_code=400,
                    detail="Name is required.",
                )

            response = register(payload.email, payload.password, full_name)

            if not response.user:
                raise HTTPException(
                    status_code=400,
                    detail="Unable to create account.",
                )

            return {
                "status": "success",
                "message": "Account created successfully.",
                "user": {
                    "id": response.user.id,
                    "email": response.user.email,
                    "full_name": full_name,
                },
                "access_token": (
                    response.session.access_token
                    if response.session
                    else None
                ),
                "refresh_token": (
                    response.session.refresh_token
                    if response.session
                    else None
                ),
            }

        except HTTPException:
            raise
        except Exception:
            logger.exception("Registration failed")
            raise HTTPException(
        status_code=400,
        detail="Unable to register. Please try again.",
    )


@router.post("/login")
async def login_user(payload: LoginRequest):

        try:
            response = login(payload.email, payload.password)

            if not response.user:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid email or password.",
                )

            return {
                "status": "success",
                "message": "Login successful.",
                "user": {
                    "id": response.user.id,
                    "email": response.user.email,
                },
                "access_token": response.session.access_token,
                "refresh_token": response.session.refresh_token,
            }

        except HTTPException:
            raise

        except Exception:
            logger.exception(
                "Login failed"
            )

            raise HTTPException(
                status_code=401,
                detail="Invalid email or password.",
            )


@router.post("/refresh")
async def refresh_auth_session(payload: RefreshSessionRequest):
        try:
            response = refresh(payload.refresh_token)
            session = getattr(response, "session", None)
            if not session:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid or expired refresh token.",
                )

            return {
                "status": "success",
                "access_token": session.access_token,
                "refresh_token": session.refresh_token,
            }

        except HTTPException:
            raise

        except Exception:
            logger.exception("Session refresh failed")
            raise HTTPException(
                status_code=401,
                detail="Unable to refresh session.",
            )



@router.get("/profile")
async def get_profile(user=Depends(get_current_user)):
    try:
        profile = load_profile(user.id)

        return {
            "status": "success",
            "data": {
                **profile,
                "id": user.id,
                "email": user.email,
            },
        }

    except Exception as error:
        logger.exception("Profile retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve profile.",
        ) from error


@router.post("/forgot-password")
async def forgot_password(payload: ForgotPasswordRequest):
    try:
        request_password_reset(payload.email)

        return {
            "status": "success",
            "message": "If an account exists with this email, a password reset link has been sent.",
        }
    except Exception:
        logger.exception("Password reset request failed")
        raise HTTPException(
            status_code=400,
            detail="Unable to process the password reset request.",
        )

@router.post("/reset-password")
async def reset_password(payload: ResetPasswordRequest):
    if len(payload.password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least 6 characters.",
        )

    try:
        user = update_password(payload.access_token, payload.password)

        if not user:
            raise HTTPException(
                status_code=401,
                detail="Invalid or expired password reset link.",
            )

        return {
            "status": "success",
            "message": "Password updated successfully.",
        }

    except HTTPException:
        raise

    except Exception as error:
        logger.exception("Password reset failed")
        raise HTTPException(
            status_code=400,
            detail="Unable to reset password.",
        ) from error