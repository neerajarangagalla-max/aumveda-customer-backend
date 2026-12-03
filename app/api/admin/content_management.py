from __future__ import annotations

from io import BytesIO
from typing import Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from app.core.security import get_current_admin
from app.services.admin import content_management_service as _admin_service

router = APIRouter(
    prefix="/admin/content-management",
    tags=["Admin Content Management"],
    dependencies=[Depends(get_current_admin)],
)

Platform = Literal["app", "web"]


class SectionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    platform: Platform
    page_key: str = Field(default="home", min_length=1, max_length=100)
    section_key: str = Field(min_length=1, max_length=150)
    section_type: str = Field(min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=500)
    subtitle: str | None = Field(default=None, max_length=1000)
    eyebrow: str | None = Field(default=None, max_length=500)
    sort_order: int = Field(default=0, ge=0)
    is_visible: bool = True
    publish_status: str = Field(default="draft", max_length=30)
    selection_mode: str = Field(default="manual", max_length=30)
    category_id: UUID | None = None
    product_limit: int | None = Field(default=12, ge=1, le=100)
    layout_config: dict[str, Any] = Field(default_factory=dict)
    content_config: dict[str, Any] = Field(default_factory=dict)


class SectionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_key: str | None = Field(default=None, min_length=1, max_length=150)
    section_type: str | None = Field(default=None, min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=500)
    subtitle: str | None = Field(default=None, max_length=1000)
    eyebrow: str | None = Field(default=None, max_length=500)
    sort_order: int | None = Field(default=None, ge=0)
    is_visible: bool | None = None
    publish_status: str | None = Field(default=None, max_length=30)
    selection_mode: str | None = Field(default=None, max_length=30)
    category_id: UUID | None = None
    product_limit: int | None = Field(default=None, ge=1, le=100)
    layout_config: dict[str, Any] | None = None
    content_config: dict[str, Any] | None = None


class VisibilityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_visible: bool


class SectionOrderItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    sort_order: int = Field(ge=0)


class SectionReorderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sections: list[SectionOrderItem] = Field(min_length=1)


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_key: str | None = Field(default=None, max_length=150)
    item_type: str = Field(min_length=1, max_length=100)
    title: str | None = Field(default=None, max_length=500)
    subtitle: str | None = Field(default=None, max_length=1000)
    description: str | None = None
    eyebrow: str | None = Field(default=None, max_length=500)
    image_url: str | None = None
    mobile_image_url: str | None = None
    video_url: str | None = None
    alt_text: str | None = Field(default=None, max_length=500)
    badge_text: str | None = Field(default=None, max_length=200)
    badge_style: str | None = Field(default=None, max_length=100)
    primary_cta_text: str | None = Field(default=None, max_length=200)
    primary_cta_url: str | None = None
    secondary_cta_text: str | None = Field(default=None, max_length=200)
    secondary_cta_url: str | None = None
    target_type: str = Field(default="none", max_length=50)
    target_id: UUID | None = None
    target_url: str | None = None
    sort_order: int = Field(default=0, ge=0)
    is_visible: bool = True
    publish_status: str = Field(default="draft", max_length=30)
    style_config: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ItemUpdate(ItemCreate):
    pass


def _database_error(exc: Exception) -> HTTPException:
    return _admin_service._database_error(exc)


def _get_section(section_id: UUID):
    return _admin_service._get_section(section_id)


@router.post("/sections/{section_id}/image", status_code=201)
async def upload_content_image(
    section_id: UUID,
    image: UploadFile = File(...),
):
    return await _admin_service.upload_content_image(section_id, image)


@router.get("")
def list_content_sections(
    platform: Platform = Query(...),
    page_key: str = Query("home", min_length=1, max_length=100),
):
    return _admin_service.list_content_sections(platform, page_key)


@router.get("/sections/{section_id}")
def get_content_section(section_id: UUID):
    return _admin_service.get_content_section(section_id)


@router.post("/sections", status_code=201)
def create_content_section(payload: SectionCreate):
    return _admin_service.create_content_section(payload)


@router.patch("/sections/{section_id}")
def update_content_section(section_id: UUID, payload: SectionUpdate):
    return _admin_service.update_content_section(section_id, payload)


@router.patch("/sections/{section_id}/visibility")
def update_content_section_visibility(
    section_id: UUID,
    payload: VisibilityUpdate,
):
    return _admin_service.update_content_section_visibility(section_id, payload)


@router.post("/sections/reorder")
def reorder_content_sections(payload: SectionReorderRequest):
    return _admin_service.reorder_content_sections(payload)


@router.delete("/sections/{section_id}")
def delete_content_section(section_id: UUID):
    return _admin_service.delete_content_section(section_id)


@router.get("/sections/{section_id}/items")
def list_content_items(section_id: UUID):
    return _admin_service.list_content_items(section_id)


@router.post("/sections/{section_id}/items", status_code=201)
def create_content_item(section_id: UUID, payload: ItemCreate):
    return _admin_service.create_content_item(section_id, payload)


@router.patch("/items/{item_id}")
def update_content_item(item_id: UUID, payload: ItemUpdate):
    return _admin_service.update_content_item(item_id, payload)


@router.delete("/items/{item_id}")
def delete_content_item(item_id: UUID):
    return _admin_service.delete_content_item(item_id)
