import logging
from uuid import UUID
from urllib.parse import unquote, urlparse

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin
from app.api.admin.orders import add_order_item_products
from app.api.admin.returns import add_return_request_details
from app.api.admin.support import get_support_ticket
from app.services.vendor.product_image_service import (
    PRODUCT_IMAGE_BUCKET,
    _public_url_for_path,
)

logger = logging.getLogger(__name__)


REFERENCE_TABLES = {
    "order": "orders",
    "orders": "orders",
    "payment": "payments",
    "payments": "payments",
    "vendor_payout": "vendor_payouts",
    "vendor_payouts": "vendor_payouts",
    "payout": "vendor_payouts",
    "refund": "refunds",
    "refunds": "refunds",
    "return_request": "return_requests",
    "return_requests": "return_requests",
    "product": "products",
    "products": "products",
    "vendor_product": "products",
    "vendor_products": "products",
    "vendor_product_updated": "products",
    "product_deletion_request": "product_deletion_requests",
    "product_deletion_requests": "product_deletion_requests",
    "product_variant": "product_variants",
    "product_variants": "product_variants",
    "shipment": "shipments",
    "shipments": "shipments",
    "support_ticket": "support_tickets",
    "support_tickets": "support_tickets",
    "vendor": "vendors",
    "vendors": "vendors",
}

SENSITIVE_NOTIFICATION_FIELDS = {
    "access_token",
    "refresh_token",
    "token",
    "password",
    "client_secret",
    "secret",
    "api_key",
    "authorization",
    "card_number",
    "cvv",
    "cvc",
    "raw_response",
    "gateway_response",
}
IMAGE_FILE_EXTENSIONS = {
    ".avif",
    ".gif",
    ".jpeg",
    ".jpg",
    ".png",
    ".svg",
    ".webp",
}
IMAGE_REFERENCE_FIELDS = {
    "image",
    "images",
    "image_url",
    "image_urls",
    "image_path",
    "mobile_image_url",
    "photo",
    "photo_url",
    "photos",
    "thumbnail",
    "thumbnail_url",
    "thumbnails",
}


from app.services.admin import notifications_service as _admin_service

router = APIRouter(
    prefix="/admin/notifications",
    tags=["Admin Notifications"],
    dependencies=[Depends(get_current_admin)],
)


def get_admin_id(current_admin):
    return _admin_service.get_admin_id(current_admin)


def is_image_reference(field_name: str, value: str) -> bool:
    return _admin_service.is_image_reference(field_name, value)


def public_notification_image_url(value: str) -> str:
    return _admin_service.public_notification_image_url(value)


def sanitize_notification_record(value, field_name: str | None = None):
    return _admin_service.sanitize_notification_record(value, field_name)


def fetch_reference_record(table_name: str, record_id: str):
    return _admin_service.fetch_reference_record(table_name, record_id)


def enrich_related_records(record: dict) -> dict:
    return _admin_service.enrich_related_records(record)


def enrich_notification(
    notification: dict,
    include_vendor: bool = False,
) -> dict:
    return _admin_service.enrich_notification(notification, include_vendor)


def enrich_notification_vendor_names(notifications: list[dict]) -> list[dict]:
    return _admin_service.enrich_notification_vendor_names(notifications)


@router.get("")
def list_notifications(
    current_admin=Depends(get_current_admin),
    is_read: bool | None = Query(default=None),
    notification_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_notifications(current_admin, is_read, notification_type, limit, offset)


@router.get("/unread-count")
def get_unread_count(
    current_admin=Depends(get_current_admin),
):
    return _admin_service.get_unread_count(current_admin)


@router.get("/{notification_id}")
def get_notification(
    notification_id: UUID,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.get_notification(notification_id, current_admin)


@router.patch("/{notification_id}/read")
def mark_notification_read(
    notification_id: UUID,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.mark_notification_read(notification_id, current_admin)


@router.patch("/{notification_id}/unread")
def mark_notification_unread(
    notification_id: UUID,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.mark_notification_unread(notification_id, current_admin)


@router.patch("/read-all")
def mark_all_notifications_read(
    current_admin=Depends(get_current_admin),
):
    return _admin_service.mark_all_notifications_read(current_admin)
