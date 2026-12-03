from typing import Literal
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.core.security import get_current_admin

from app.services.customer_notifications import create_customer_notification
import logging

logger = logging.getLogger(__name__)
from app.services.admin import orders_service as _admin_service

router = APIRouter(
    prefix="/admin/orders",
    tags=["Admin Orders"],
    dependencies=[Depends(get_current_admin)],
)



class OrderStatusUpdate(BaseModel):
    status: Literal[
        "placed",
        "processing",
        "partially_shipped",
        "shipped",
        "out_for_delivery",
        "delivered",
        "cancelled",
        "returned",
    ]


class CodPaymentStatusUpdate(BaseModel):
    payment_status: Literal["paid"]



ALLOWED_ORDER_TRANSITIONS = {
    "placed": {"processing", "cancelled"},
    "processing": {"shipped", "cancelled"},
    "shipped": {"out_for_delivery", "delivered"},
    "out_for_delivery": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
    "returned": set(),
}


def add_order_item_products(orders: list[dict]) -> list[dict]:
    return _admin_service.add_order_item_products(orders)



@router.get("")
def list_orders(
    status_filter: str | None = Query(default=None, alias="status"),
    payment_method_filter: Literal["cod", "online"] | None = Query(
        default=None,
        alias="payment_method",
    ),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_orders(status_filter, payment_method_filter, search, limit, offset)


@router.get("/{order_id}")
def get_order(order_id: str):
    return _admin_service.get_order(order_id)

@router.get("/{order_id}/invoice")
def download_invoice(order_id: str):
    return _admin_service.download_invoice(order_id)



@router.patch("/{order_id}/payment-status")
def mark_cod_payment_successful(
    order_id: str,
    payload: CodPaymentStatusUpdate,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.mark_cod_payment_successful(order_id, payload, current_admin)


@router.patch("/{order_id}/status")
def update_order_status(
    order_id: str,
    payload: OrderStatusUpdate,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.update_order_status(order_id, payload, current_admin)
