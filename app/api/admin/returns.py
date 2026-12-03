
import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.security import get_current_admin

from app.services.customer_notifications import create_customer_notification

logger = logging.getLogger(__name__)

from app.services.admin import returns_service as _admin_service

router = APIRouter(
    prefix="/admin/returns",
    tags=["Admin Returns"],
    dependencies=[Depends(get_current_admin)],
)

ALLOWED_RETURN_STATUSES = {
    "requested",
    "under_review",
    "approved",
    "rejected",
    "pickup_scheduled",
    "item_received",
    "replacement_processing",
    "refund_processing",
    "completed",
    "cancelled",
}

ALLOWED_RETURN_TRANSITIONS = {
    "requested": {"under_review", "approved", "rejected", "cancelled"},
    "under_review": {"approved", "rejected", "cancelled"},
    "approved": {"cancelled"},
    "pickup_scheduled": {"cancelled"},
    "item_received": set(),
    "replacement_processing": set(),
    "refund_processing": {"completed"},
    "rejected": set(),
    "completed": set(),
    "cancelled": set(),
}

PENDING_RETURN_STATUSES = {"requested", "under_review"}



class ReturnStatusUpdate(BaseModel):
    status: Literal[
        "under_review",
        "approved",
        "rejected",
        "pickup_scheduled",
        "item_received",
        "replacement_processing",
        "refund_processing",
        "completed",
        "cancelled",
    ]
    notes: str | None = Field(default=None, max_length=1000)


def ensure_vendor_approval_notification(return_request: dict) -> None:
    return _admin_service.ensure_vendor_approval_notification(return_request)


def notify_customer_return_status(return_request: dict) -> None:
    return _admin_service.notify_customer_return_status(return_request)


def add_return_request_details(return_requests: list[dict]) -> list[dict]:
    return _admin_service.add_return_request_details(return_requests)


@router.get("")
def list_return_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_return_requests(status_filter, limit, offset)



@router.patch("/{return_id}/status")
def update_return_status(
    return_id: UUID,
    payload: ReturnStatusUpdate,
):
    return _admin_service.update_return_status(return_id, payload)

   
