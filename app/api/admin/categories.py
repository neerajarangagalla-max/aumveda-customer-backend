
import re
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.core.security import get_current_admin
from app.services.admin import categories_service as _admin_service

router = APIRouter(
    prefix="/admin/categories",
    tags=["Admin Categories"],
    dependencies=[Depends(get_current_admin)],
)


class CategoryFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    slug: str | None = Field(default=None, max_length=180)
    parent_id: UUID | None = None
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=2048)
    show_on_home: bool = False
    home_sort_order: int = Field(default=0, ge=0)
    sort_order: int = Field(default=0, ge=0)
    is_active: bool = True


class CategoryCreate(CategoryFields):
    pass


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    slug: str | None = Field(default=None, max_length=180)
    parent_id: UUID | None = None
    description: str | None = None
    image_url: str | None = Field(default=None, max_length=2048)
    show_on_home: bool | None = None
    home_sort_order: int | None = Field(default=None, ge=0)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


def make_slug(value: str) -> str:
    return _admin_service.make_slug(value)


def category_exists(category_id: str) -> bool:
    return _admin_service.category_exists(category_id)


def validate_parent(category_id: str | None, parent_id: str | None):
    return _admin_service.validate_parent(category_id, parent_id)


def check_database_error(exc: Exception) -> HTTPException:
    return _admin_service.check_database_error(exc)


@router.get("")
def list_categories():
    return _admin_service.list_categories()


@router.post("", status_code=201)
def create_category(payload: CategoryCreate):
    return _admin_service.create_category(payload)


@router.patch("/{category_id}")
def update_category(category_id: UUID, payload: CategoryUpdate):
    return _admin_service.update_category(category_id, payload)


@router.post("/{category_id}/image")
async def upload_category_image(
    category_id: UUID,
    file: UploadFile = File(...),
):
    return await _admin_service.upload_category_image(category_id, file)


@router.delete("/{category_id}")
def delete_category(category_id: UUID):
    return _admin_service.delete_category(category_id)
