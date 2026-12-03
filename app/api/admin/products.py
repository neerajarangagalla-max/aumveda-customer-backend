import logging
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin

from app.schemas.admin.products import (
    AdminProductCreate,
    AdminProductUpdate,
)

from app.services.admin import products_service as _admin_service

router = APIRouter(
    prefix="/admin/products",
    tags=["Admin Products"],
    dependencies=[Depends(get_current_admin)],
)

logger = logging.getLogger(__name__)

ProductStatus = Literal[
    "draft", "pending", "active", "rejected", "archived"
]

ApprovalStatus = Literal[
    "pending", "approved", "rejected"
]


def _database_error(exc: Exception) -> HTTPException:
    return _admin_service._database_error(exc)


# ---------------------------------------------------------
# LIST PRODUCTS
# ---------------------------------------------------------

@router.get("")
def list_products(
    status_filter: ProductStatus | None = Query(
        default=None,
        alias="status",
    ),
    approval_status: ApprovalStatus | None = Query(
        default=None,
        alias="approval_status",
    ),
    search: str | None = None,
    category_id: UUID | None = None,
    vendor_id: UUID | None = None,
    featured: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_products(status_filter, approval_status, search, category_id, vendor_id, featured, limit, offset)


# ---------------------------------------------------------
# GET PRODUCT
# ---------------------------------------------------------

@router.get("/{product_id}")
def get_product(product_id: UUID):
    return _admin_service.get_product(product_id)


# ---------------------------------------------------------
# CREATE PRODUCT
# KEEP EXISTING ADMIN CREATION FLOW
# ---------------------------------------------------------

@router.post("", status_code=201)
def create_product(payload: AdminProductCreate):
    return _admin_service.create_product(payload)


# ---------------------------------------------------------
# UPDATE PRODUCT
# EXISTING ADMIN UPDATE FLOW
# ---------------------------------------------------------

@router.patch("/{product_id}")
def update_product(
    product_id: UUID,
    payload: AdminProductUpdate,
):
    return _admin_service.update_product(product_id, payload)


# ---------------------------------------------------------
# EXISTING PRODUCT STATUS UPDATE
# ---------------------------------------------------------

@router.patch("/{product_id}/status")
def update_product_status(
    product_id: UUID,
    new_status: ProductStatus,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.update_product_status(
        product_id,
        new_status,
        current_admin,
    )


# ---------------------------------------------------------
# APPROVE / REJECT PRODUCT
# ---------------------------------------------------------

def _get_vendor_notification_recipients(vendor_id: str) -> list[str]:
    return _admin_service._get_vendor_notification_recipients(vendor_id)


def _notify_vendor_of_product_rejection(
    product_id: str,
    product_name: str,
    reason: str,
    recipient_ids: list[str],
) -> None:
    return _admin_service._notify_vendor_of_product_rejection(product_id, product_name, reason, recipient_ids)


@router.patch("/{product_id}/approval")
def update_product_approval(
    product_id: UUID,
    approval_status: ApprovalStatus,
    rejection_reason: str | None = Query(
        default=None,
        max_length=1000,
    ),
    current_admin=Depends(get_current_admin),
):
    return _admin_service.update_product_approval(
        product_id,
        approval_status,
        rejection_reason,
        current_admin,
    )


@router.patch("/{product_id}/deletion-request/{request_id}/approval")
def review_product_deletion_request(
    product_id: UUID,
    request_id: UUID,
    approval_status: Literal["approved", "rejected"],
    current_admin=Depends(get_current_admin),
):
    return _admin_service.review_product_deletion_request(product_id, request_id, approval_status, current_admin)


# ---------------------------------------------------------
# ARCHIVE PRODUCT
# ---------------------------------------------------------

@router.delete("/{product_id}")
def archive_product(
    product_id: UUID,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.archive_product(
        product_id,
        current_admin,
    )
