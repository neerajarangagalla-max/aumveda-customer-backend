import logging
import re
import secrets
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.password_policy import validate_password
from app.core.security import get_current_admin
from app.services.admin import vendors_service as _admin_service

router = APIRouter(
    prefix="/admin/vendors",
    tags=["Admin Vendors"],
    dependencies=[Depends(get_current_admin)],
)

VendorStatus = Literal[
    "approved",
    "rejected",
    "suspended",
    "pending",
]

logger = logging.getLogger(__name__)


def _product_approval_status(product: dict) -> str:
    return _admin_service._product_approval_status(product)


# ============================================================
# CREATE VENDOR REQUEST
# ============================================================

class CreateVendorRequest(BaseModel):
    business_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
    )

    email: EmailStr

    phone: str = Field(
        ...,
        min_length=5,
        max_length=50,
    )

    password: str = Field(
        ...,
        min_length=8,
        max_length=100,
    )

    @field_validator("password")
    @classmethod
    def enforce_password_policy(cls, value: str) -> str:
        return validate_password(value)

    legal_name: str | None = Field(
        default=None,
        max_length=255,
    )

    description: str | None = None

    address_line1: str | None = Field(
        default=None,
        max_length=255,
    )

    address_line2: str | None = Field(
        default=None,
        max_length=255,
    )

    city: str | None = Field(
        default=None,
        max_length=100,
    )

    state: str | None = Field(
        default=None,
        max_length=100,
    )

    postal_code: str | None = Field(
        default=None,
        max_length=20,
    )

    country: str = Field(
        default="India",
        max_length=100,
    )

    commission_rate: float = Field(
        default=0,
        ge=0,
        le=100,
    )


# ============================================================
# HELPERS
# ============================================================

def generate_vendor_slug(
    business_name: str,
) -> str:

    return _admin_service.generate_vendor_slug(business_name)


def rollback_vendor_creation(
    vendor_id: str | None,
    auth_user_id: str | None,
) -> None:

    return _admin_service.rollback_vendor_creation(vendor_id, auth_user_id)


def database_error(
    exc: Exception,
) -> HTTPException:

    return _admin_service.database_error(exc)


# ============================================================
# CREATE VENDOR
# ============================================================

@router.post("/create")
def create_vendor(
    payload: CreateVendorRequest,
    current_admin=Depends(get_current_admin),
):

    return _admin_service.create_vendor(payload, current_admin)


# ============================================================
# LIST VENDORS
# ============================================================

@router.get("")
def list_vendors(
    status_filter: VendorStatus | None = Query(
        default=None,
        alias="status",
    ),
    search: str | None = Query(
        default=None,
        max_length=100,
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):

    return _admin_service.list_vendors(status_filter, search, limit, offset)


# ============================================================
# VENDOR DETAILS
#
# GET /admin/vendors/{vendor_id}
#
# Returns:
# - Vendor business information
# - Products
# - Team members
# - Orders
# - Earnings
# - Ledger
# - Payouts
# - Branding requests
# - Profile change requests
# ============================================================

@router.get("/summary")
def get_vendor_summary():
    return _admin_service.get_vendor_summary()


@router.get("/{vendor_id}")
def get_vendor(
    vendor_id: UUID,
):

    return _admin_service.get_vendor(vendor_id)


# ============================================================
# UPDATE VENDOR STATUS
# ============================================================

@router.patch("/{vendor_id}/status")
def update_vendor_status(
    vendor_id: UUID,
    new_status: VendorStatus,
):

    return _admin_service.update_vendor_status(vendor_id, new_status)


# ============================================================
# UPDATE VENDOR ACTIVE STATUS
# ============================================================

@router.patch("/{vendor_id}/active")
def update_vendor_active_status(
    vendor_id: UUID,
    is_active: bool,
):

    return _admin_service.update_vendor_active_status(vendor_id, is_active)
@router.get("/{vendor_id}/details")
def get_vendor_details(vendor_id: UUID):
    return _admin_service.get_vendor_details(vendor_id)
