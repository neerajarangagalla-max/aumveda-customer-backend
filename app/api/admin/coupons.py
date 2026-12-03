
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.security import get_current_admin
from app.services.admin import coupons_service as _admin_service

router = APIRouter(
    prefix="/admin/coupons",
    tags=["Admin Coupons"],
    dependencies=[Depends(get_current_admin)],
)

DiscountType = Literal["percentage", "fixed_amount"]


class CouponCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=3, max_length=40)
    description: str | None = None

    discount_type: DiscountType
    discount_value: float = Field(gt=0)

    min_order_value: float = Field(default=0, ge=0)
    max_discount_amount: float | None = Field(default=None, gt=0)

    starts_at: datetime
    expires_at: datetime

    usage_limit: int | None = Field(default=None, gt=0)
    per_customer_limit: int = Field(default=1, gt=0)

    first_order_only: bool = False
    is_active: bool = True
    product_ids: list[UUID] = Field(default_factory=list)
    category_ids: list[UUID] = Field(default_factory=list)
    display_locations: list[
        Literal["home", "cart", "checkout", "product_details"]
    ] = Field(default_factory=list)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        value = value.strip().upper()

        if not all(c.isalnum() or c in "_-" for c in value):
            raise ValueError(
                "Coupon code may contain only letters, numbers, "
                "hyphens and underscores."
            )

        return value

    @field_validator("product_ids", "category_ids")
    @classmethod
    def unique_target_ids(cls, value: list[UUID]) -> list[UUID]:
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def validate_coupon(self):
        if self.discount_type == "percentage" and self.discount_value > 100:
            raise ValueError("Percentage discount cannot exceed 100.")

        if self.expires_at <= self.starts_at:
            raise ValueError("Expiry must be later than the start date.")

        return self


class CouponUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str | None = Field(default=None, min_length=3, max_length=40)
    description: str | None = None

    discount_type: DiscountType | None = None
    discount_value: float | None = Field(default=None, gt=0)

    min_order_value: float | None = Field(default=None, ge=0)
    max_discount_amount: float | None = Field(default=None, gt=0)

    starts_at: datetime | None = None
    expires_at: datetime | None = None

    usage_limit: int | None = Field(default=None, gt=0)
    per_customer_limit: int | None = Field(default=None, gt=0)

    first_order_only: bool | None = None
    is_active: bool | None = None
    product_ids: list[UUID] | None = None
    category_ids: list[UUID] | None = None
    display_locations: list[
        Literal["home", "cart", "checkout", "product_details"]
    ] | None = None

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip().upper()

        if not all(c.isalnum() or c in "_-" for c in value):
            raise ValueError(
                "Coupon code may contain only letters, numbers, "
                "hyphens and underscores."
            )

        return value

    @field_validator("product_ids", "category_ids")
    @classmethod
    def unique_target_ids(
        cls,
        value: list[UUID] | None,
    ) -> list[UUID] | None:
        return list(dict.fromkeys(value)) if value is not None else None


def database_error(exc: Exception) -> HTTPException:
    return _admin_service.database_error(exc)


def load_coupon_targets(coupons: list[dict]) -> list[dict]:
    return _admin_service.load_coupon_targets(coupons)


def replace_coupon_targets(
    coupon_id: UUID | str,
    product_ids: list[UUID] | None,
    category_ids: list[UUID] | None,
):
    return _admin_service.replace_coupon_targets(coupon_id, product_ids, category_ids)


def get_coupon(coupon_id: UUID):
    return _admin_service.get_coupon(coupon_id)


def validate_dates(starts_at, expires_at):
    return _admin_service.validate_dates(starts_at, expires_at)


@router.get("")
def list_coupons(
    search: str | None = None,
    is_active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_coupons(search, is_active, limit, offset)


@router.get("/{coupon_id}")
def get_coupon_details(coupon_id: UUID):
    return _admin_service.get_coupon_details(coupon_id)


@router.post("", status_code=201)
def create_coupon(payload: CouponCreate):
    return _admin_service.create_coupon(payload)


@router.patch("/{coupon_id}")
def update_coupon(
    coupon_id: UUID,
    payload: CouponUpdate,
):
    return _admin_service.update_coupon(coupon_id, payload)


@router.patch("/{coupon_id}/active")
def update_coupon_active_status(
    coupon_id: UUID,
    is_active: bool,
):
    return _admin_service.update_coupon_active_status(coupon_id, is_active)
