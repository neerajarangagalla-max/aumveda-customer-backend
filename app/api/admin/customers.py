import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from app.core.security import get_current_admin

from app.services.admin import customers_service as _admin_service

router = APIRouter(
    prefix="/admin/customers",
    tags=["Admin Customers"],
    dependencies=[Depends(get_current_admin)],
)

logger = logging.getLogger(__name__)


def _get_auth_email(user_id: str) -> str | None:
    return _admin_service._get_auth_email(user_id)


class CustomerUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)


@router.get("")
def list_customers(
    search: str | None = None,
    active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_customers(search, active, limit, offset)


@router.get("/{customer_id}")
def get_customer(customer_id: str):
    return _admin_service.get_customer(customer_id)


@router.patch("/{customer_id}")
def update_customer(customer_id: str, payload: CustomerUpdate):
    return _admin_service.update_customer(customer_id, payload)


@router.patch("/{customer_id}/active")
def set_customer_active(customer_id: str, is_active: bool):
    return _admin_service.set_customer_active(customer_id, is_active)
