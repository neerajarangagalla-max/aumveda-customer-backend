import logging
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException, status

from app.core.supabase import supabase_admin

logger = logging.getLogger(__name__)

TABLE_NAME = "web_push_subscriptions"


def register_web_push_subscription(
    *,
    recipient_id: str,
    recipient_role: str,
    vendor_id: str | None,
    subscription: dict[str, Any],
):
    endpoint = subscription.get("endpoint")
    keys = subscription.get("keys")

    parsed_endpoint = (
        urlparse(endpoint)
        if isinstance(endpoint, str)
        else None
    )

    if (
        not parsed_endpoint
        or parsed_endpoint.scheme != "https"
        or not parsed_endpoint.netloc
        or len(endpoint) > 2048
        or not isinstance(keys, dict)
        or not isinstance(keys.get("p256dh"), str)
        or not keys["p256dh"]
        or not isinstance(keys.get("auth"), str)
        or not keys["auth"]
        or recipient_role not in {"customer", "vendor"}
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The web push subscription is invalid.",
        )

    try:
        (
            supabase_admin
            .table(TABLE_NAME)
            .upsert(
                {
                    "subscription_endpoint": endpoint,
                    "recipient_id": recipient_id,
                    "recipient_role": recipient_role,
                    "vendor_id": vendor_id,
                    "subscription": subscription,
                    "updated_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                },
                on_conflict="subscription_endpoint",
            )
            .execute()
        )

        return {
            "status": "success",
            "message": "Web push subscription registered.",
        }

    except Exception as exc:
        logger.error(
            "Web push subscription registration failed. "
            "exception_type=%s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to register this browser for notifications.",
        ) from exc
