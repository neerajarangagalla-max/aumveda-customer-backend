import logging
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.routes.orders import get_current_customer_id
from app.services.customer.notifications_service import (
    list_notifications,
    mark_all_read,
    mark_read,
    register_customer_push_token,
)
from app.services.web_push_subscription_service import (
    register_web_push_subscription,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/notifications",
    tags=["Customer Notifications"],
)


class RegisterCustomerDeviceTokenPayload(BaseModel):
    expo_push_token: str = Field(
        min_length=1,
        max_length=255,
    )
    platform: Literal["android", "ios"]


class RegisterWebPushSubscriptionPayload(BaseModel):
    subscription: dict[str, Any]


@router.post("/device-token")
def register_customer_device_token(
    payload: RegisterCustomerDeviceTokenPayload,
    customer_id: str = Depends(get_current_customer_id),
):
    return register_customer_push_token(
        customer_id=customer_id,
        expo_push_token=payload.expo_push_token,
        platform=payload.platform,
    )


@router.post("/web-subscription")
def register_customer_web_push_subscription(
    payload: RegisterWebPushSubscriptionPayload,
    customer_id: str = Depends(get_current_customer_id),
):
    return register_web_push_subscription(
        recipient_id=customer_id,
        recipient_role="customer",
        vendor_id=None,
        subscription=payload.subscription,
    )


@router.get("")
def list_customer_notifications(
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        notifications_result, unread_result = list_notifications(
            customer_id, limit, offset
        )

        return {
            "items": notifications_result.data or [],
            "total": notifications_result.count or 0,
            "unread_count": unread_result.count or 0,
            "limit": limit,
            "offset": offset,
        }

    except Exception as exc:
        logger.exception(
            "Failed to retrieve customer notifications for %s",
            customer_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve notifications.",
        ) from exc


@router.patch("/read-all")
def mark_all_customer_notifications_read(
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        result = mark_all_read(customer_id)

        return {
            "message": "All notifications marked as read.",
            "updated_count": len(result.data or []),
        }

    except Exception as exc:
        logger.exception(
            "Failed to mark customer notifications read for %s",
            customer_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to mark notifications as read.",
        ) from exc


@router.patch("/{notification_id}/read")
def mark_customer_notification_read(
    notification_id: UUID,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        result = mark_read(customer_id, str(notification_id))

        if not result.data:
            raise HTTPException(
                status_code=404,
                detail="Notification not found.",
            )

        return {
            "message": "Notification marked as read.",
            "notification": result.data[0],
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Failed to mark customer notification %s as read",
            notification_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to update notification.",
        ) from exc
