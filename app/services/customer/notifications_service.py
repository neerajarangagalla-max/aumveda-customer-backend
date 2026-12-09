import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status

from app.core.supabase import supabase, supabase_admin

logger = logging.getLogger(__name__)

CUSTOMER_PUSH_TOKEN_TABLE_NAME = "customer_push_tokens"


def register_customer_push_token(
    customer_id: str,
    expo_push_token: str,
    platform: str,
):
    token = expo_push_token.strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A device push token is required.",
        )

    try:
        (
            supabase_admin
            .table(CUSTOMER_PUSH_TOKEN_TABLE_NAME)
            .upsert(
                {
                    "expo_push_token": token,
                    "customer_id": customer_id,
                    "platform": platform,
                    "updated_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                },
                on_conflict="expo_push_token",
            )
            .execute()
        )

        return {
            "status": "success",
            "message": "Customer device push token registered.",
        }

    except Exception as exc:
        logger.exception(
            "Unable to register customer push token."
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to register this device for notifications.",
        ) from exc


def list_notifications(customer_id: str, limit: int, offset: int):
    notifications = (
        supabase.table("notifications")
        .select(
            "id, title, message, notification_type, reference_type, "
            "reference_id, is_read, created_at",
            count="exact",
        )
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .order("created_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
    )
    unread = (
        supabase.table("notifications")
        .select("id", count="exact")
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .eq("is_read", False)
        .limit(1)
        .execute()
    )
    return notifications, unread


def mark_all_read(customer_id: str):
    return (
        supabase.table("notifications")
        .update({"is_read": True})
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .eq("is_read", False)
        .select("id")
        .execute()
    )


def mark_read(customer_id: str, notification_id: str):
    return (
        supabase.table("notifications")
        .update({"is_read": True})
        .eq("id", str(notification_id))
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .select("id, is_read")
        .execute()
    )
