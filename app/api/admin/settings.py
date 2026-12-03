from datetime import datetime, timezone
from io import BytesIO
import logging
import re
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from PIL import Image
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.core.security import get_current_admin


logger = logging.getLogger(__name__)
from app.services.admin import settings_service as _admin_service

router = APIRouter(
    prefix="/admin/settings",
    tags=["Admin Settings"],
    dependencies=[Depends(get_current_admin)],
)

SENSITIVE_SETTING_PATTERN = re.compile(
    r"password|secret|token|credential|private.?key|service.?role|api.?key",
    re.IGNORECASE,
)


class BrandingSettingUpdate(BaseModel):
    site_name: str = Field(max_length=100)
    logo_url: str = Field(max_length=2048)
    favicon_url: str = Field(max_length=2048)

    @field_validator("site_name")
    @classmethod
    def validate_site_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Site name cannot be empty.")
        return normalized

    @field_validator("logo_url", "favicon_url")
    @classmethod
    def validate_asset_url(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            return normalized

        parsed = urlsplit(normalized)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.username
            or parsed.password
        ):
            raise ValueError("Logo and favicon URLs must be public HTTP(S) URLs.")
        return normalized


class InventoryThresholdUpdate(BaseModel):
    setting_value: int = Field(ge=0, le=100000, strict=True)


def save_setting(setting_key: str, setting_value):
    return _admin_service.save_setting(setting_key, setting_value)


def redact_sensitive_values(value):
    return _admin_service.redact_sensitive_values(value)


@router.get("")
def list_site_settings():
    return _admin_service.list_site_settings()


@router.patch("/branding")
async def update_branding_settings(
    site_name: str = Form(...),
    logo_url: str = Form(default=""),
    favicon_url: str = Form(default=""),
    logo_file: UploadFile | None = File(default=None),
):
    return await _admin_service.update_branding_settings(site_name, logo_url, favicon_url, logo_file)


@router.patch("/inventory.low_stock_threshold")
def update_inventory_threshold(payload: InventoryThresholdUpdate):
    return _admin_service.update_inventory_threshold(payload)
