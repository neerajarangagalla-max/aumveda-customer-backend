
"""Admin-only product image upload and replacement operations."""

from __future__ import annotations

import logging
import uuid
from urllib.parse import unquote, urlparse

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)

from app.core.config import settings
from app.core.security import get_current_admin


logger = logging.getLogger(__name__)

from app.services.admin import product_images_service as _admin_service

router = APIRouter(
    prefix="/admin/products",
    tags=["Admin Product Images"],
    dependencies=[Depends(get_current_admin)],
)

BUCKET = "product_images"
MAX_IMAGE_BYTES = 5 * 1024 * 1024

ALLOWED_TYPES = {
    "image/jpeg": (
        "jpg",
        lambda b: b.startswith(b"\xff\xd8\xff"),
    ),
    "image/png": (
        "png",
        lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    ),
    "image/webp": (
        "webp",
        lambda b: (
            len(b) >= 12
            and b[:4] == b"RIFF"
            and b[8:12] == b"WEBP"
        ),
    ),
}


def _validate_image(content_type: str | None, content: bytes) -> str:
    return _admin_service._validate_image(content_type, content)


async def _read_and_validate(file: UploadFile):
    return await _admin_service._read_and_validate(file)


def _remove_new_object(object_path: str) -> None:
    return _admin_service._remove_new_object(object_path)


def _upload_unique_image(
    product_id: str,
    image_id: str,
    extension: str,
    content_type: str,
    content: bytes,
) -> tuple[str, str]:

    return _admin_service._upload_unique_image(product_id, image_id, extension, content_type, content)


def _storage_path_from_public_url(
    image_url: str | None,
) -> str | None:

    return _admin_service._storage_path_from_public_url(image_url)


def _delete_old_object_if_unreferenced(
    old_url: str | None,
    image_id: str,
) -> None:

    return _admin_service._delete_old_object_if_unreferenced(old_url, image_id)


@router.post("/{product_id}/images/{image_id}/replace")
async def replace_product_image(
    product_id: uuid.UUID,
    image_id: uuid.UUID,
    file: UploadFile = File(...),
):
    return await _admin_service.replace_product_image(product_id, image_id, file)


@router.post("/{product_id}/images", status_code=201)
async def add_product_image(
    product_id: uuid.UUID,
    file: UploadFile = File(...),
    alt_text: str | None = Form(default=None),
    sort_order: int = Form(default=0, ge=0),
    is_primary: bool = Form(default=False),
    variant_id: uuid.UUID | None = Form(default=None),
):
    return await _admin_service.add_product_image(product_id, file, alt_text, sort_order, is_primary, variant_id)
