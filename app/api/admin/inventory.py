
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.security import get_current_admin



logger = logging.getLogger(__name__)

from app.services.admin import inventory_service as _admin_service

router = APIRouter(
    prefix="/admin/inventory",
    tags=["Admin Inventory"],
    dependencies=[Depends(get_current_admin)],
)


class InventoryAdjustmentRequest(BaseModel):
    variant_id: str
    action: Literal["add", "remove"]
    quantity: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=500)


def get_default_low_stock_threshold() -> int | None:
    return _admin_service.get_default_low_stock_threshold()


def enrich_transaction_items(items: list[dict]) -> list[dict]:
    return _admin_service.enrich_transaction_items(items)


@router.get("/transactions")
def list_inventory_transactions(
    variant_id: str | None = None,
    vendor_id: str | None = None,
    transaction_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_inventory_transactions(variant_id, vendor_id, transaction_type, limit, offset)


@router.get("/transactions/{transaction_id}")
def get_inventory_transaction(transaction_id: str):
    return _admin_service.get_inventory_transaction(transaction_id)


@router.get("/stock")
def list_inventory_stock(
    search: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_inventory_stock(search, limit, offset)


@router.post("/stock/adjust")
def adjust_inventory_stock(payload: InventoryAdjustmentRequest):
    return _admin_service.adjust_inventory_stock(payload)
