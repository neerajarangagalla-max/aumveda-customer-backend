"""
AUMVEDA Vendor Backend
Vendor Notifications API

API endpoints:
POST   /api/v1/vendor/notifications/device-token
POST   /api/v1/vendor/notifications/web-subscription
GET    /api/v1/vendor/notifications
GET    /api/v1/vendor/notifications/unread-count
PATCH  /api/v1/vendor/notifications/read-all
PATCH  /api/v1/vendor/notifications/{notification_id}/read

Access:
- Approved Vendor Owners
- Active authorized vendor employees
- Personal notifications only
"""

from typing import Any, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Query,
)
from pydantic import BaseModel, Field

from app.dependencies.vendor import (
    get_approved_vendor,
)

from app.services.vendor.notification_service import (
    list_vendor_notifications,
    get_unread_notification_count,
    mark_notification_as_read,
    mark_all_notifications_as_read,
    register_vendor_push_token,
)
from app.services.web_push_subscription_service import (
    register_web_push_subscription,
)


router = APIRouter(
    prefix="/notifications",
    tags=["Vendor Notifications"],
)


class RegisterDeviceTokenPayload(BaseModel):
    expo_push_token: str = Field(
        min_length=1,
        max_length=255,
    )
    platform: Literal["android", "ios"]


class RegisterWebPushSubscriptionPayload(BaseModel):
    subscription: dict[str, Any]


# ============================================================
# AUTHENTICATED RECIPIENT
# ============================================================

def _get_recipient_context(
    vendor_context: dict,
):
    membership = vendor_context["membership"]

    member_role = str(
        membership.get("member_role") or ""
    ).strip().lower()

    return {
        "user_id": str(
            vendor_context["user_id"]
        ),
        "is_owner": (
            member_role == "owner"
        ),
    }


# ============================================================
# REGISTER DEVICE PUSH TOKEN
# ============================================================

@router.post("/device-token")
def register_device_token(
    payload: RegisterDeviceTokenPayload,
    vendor_context=Depends(
        get_approved_vendor
    ),
):
    return register_vendor_push_token(
        user_id=str(vendor_context["user_id"]),
        vendor_id=str(vendor_context["vendor_id"]),
        expo_push_token=payload.expo_push_token,
        platform=payload.platform,
    )


@router.post("/web-subscription")
def register_vendor_web_push_subscription(
    payload: RegisterWebPushSubscriptionPayload,
    vendor_context=Depends(
        get_approved_vendor
    ),
):
    return register_web_push_subscription(
        recipient_id=str(vendor_context["user_id"]),
        recipient_role="vendor",
        vendor_id=str(vendor_context["vendor_id"]),
        subscription=payload.subscription,
    )


# ============================================================
# LIST NOTIFICATIONS
# ============================================================

@router.get("")
def vendor_notifications(
    read_status: Literal[
        "all",
        "read",
        "unread",
    ] = Query("all"),

    notification_type: str | None = Query(
        None,
        min_length=1,
        max_length=100,
    ),

    limit: int = Query(
        20,
        ge=1,
        le=100,
    ),

    offset: int = Query(
        0,
        ge=0,
    ),

    vendor_context=Depends(
        get_approved_vendor
    ),
):
    recipient = _get_recipient_context(
        vendor_context
    )

    return list_vendor_notifications(
        **recipient,
        read_status=read_status,
        notification_type=notification_type,
        limit=limit,
        offset=offset,
    )


# ============================================================
# UNREAD COUNT
# ============================================================

@router.get("/unread-count")
def vendor_notification_unread_count(
    vendor_context=Depends(
        get_approved_vendor
    ),
):
    recipient = _get_recipient_context(
        vendor_context
    )

    return get_unread_notification_count(
        **recipient,
    )


# ============================================================
# MARK ALL AS READ
# ============================================================

@router.patch("/read-all")
def vendor_notifications_read_all(
    vendor_context=Depends(
        get_approved_vendor
    ),
):
    recipient = _get_recipient_context(
        vendor_context
    )

    return mark_all_notifications_as_read(
        **recipient,
    )


# ============================================================
# MARK SINGLE NOTIFICATION AS READ
# ============================================================

@router.patch("/{notification_id}/read")
def vendor_notification_read(
    notification_id: UUID,

    vendor_context=Depends(
        get_approved_vendor
    ),
):
    recipient = _get_recipient_context(
        vendor_context
    )

    return mark_notification_as_read(
        **recipient,
        notification_id=str(
            notification_id
        ),
    )