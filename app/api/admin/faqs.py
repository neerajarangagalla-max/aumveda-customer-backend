import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.security import get_current_admin
from app.services.admin import faqs_service as _admin_service

router = APIRouter(
    prefix="/admin/faqs",
    tags=["Admin FAQs"],
    dependencies=[Depends(get_current_admin)],
)

logger = logging.getLogger(__name__)


# ============================================================
# Schemas
# ============================================================

class FAQCategoryCreate(BaseModel):
    name: str
    slug: str
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True


class FAQCategoryUpdate(BaseModel):
    name: str | None = None
    slug: str | None = None
    description: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class FAQCreate(BaseModel):
    category_id: str
    question: str
    answer: str
    keywords: list[str] = Field(default_factory=list)
    priority: int = 0
    sort_order: int = 0
    is_active: bool = True


class FAQUpdate(BaseModel):
    category_id: str | None = None
    question: str | None = None
    answer: str | None = None
    keywords: list[str] | None = None
    priority: int | None = None
    sort_order: int | None = None
    is_active: bool | None = None


# ============================================================
# Dashboard / Summary
# ============================================================

@router.get("/summary")
async def faq_summary():
    return await _admin_service.faq_summary()


# ============================================================
# Categories
# ============================================================

@router.get("/categories")
async def admin_faq_categories():
    return await _admin_service.admin_faq_categories()


@router.post("/categories")
async def create_faq_category(payload: FAQCategoryCreate):
    return await _admin_service.create_faq_category(payload)


@router.put("/categories/{category_id}")
async def update_faq_category(
    category_id: str,
    payload: FAQCategoryUpdate,
):
    return await _admin_service.update_faq_category(category_id, payload)


@router.delete("/categories/{category_id}")
async def delete_faq_category(category_id: str):
    return await _admin_service.delete_faq_category(category_id)


# ============================================================
# FAQs
# ============================================================

@router.get("")
async def admin_faqs(
    category_id: str | None = None,
    is_active: bool | None = None,
):
    return await _admin_service.admin_faqs(category_id, is_active)


@router.get("/{faq_id}")
async def admin_faq(faq_id: str):
    return await _admin_service.admin_faq(faq_id)


@router.post("")
async def create_faq(payload: FAQCreate):
    return await _admin_service.create_faq(payload)


@router.put("/{faq_id}")
async def update_faq(
    faq_id: str,
    payload: FAQUpdate,
):
    return await _admin_service.update_faq(faq_id, payload)


@router.patch("/{faq_id}/status")
async def update_faq_status(
    faq_id: str,
    is_active: bool,
):
    return await _admin_service.update_faq_status(faq_id, is_active)

@router.delete("/{faq_id}")
async def delete_faq(faq_id: str):
    return await _admin_service.delete_faq(faq_id)
