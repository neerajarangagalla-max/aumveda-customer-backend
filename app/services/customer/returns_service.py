import logging
import time

import httpx

from app.core.supabase import supabase

logger = logging.getLogger(__name__)


def execute_read_with_retry(query_factory, attempts=3):
    for attempt in range(attempts):
        try:
            return query_factory().execute()
        except (httpx.TransportError, httpx.TimeoutException):
            if attempt == attempts - 1:
                raise
            delay = 0.5 * (2 ** attempt)
            logger.warning(
                "Supabase read failed; retrying in %.1f seconds (attempt %s/%s).",
                delay,
                attempt + 1,
                attempts,
            )
            time.sleep(delay)


def create_return_request(customer_id: str, payload: dict):
    return supabase.rpc(
        "create_customer_return_request",
        {
            "p_customer_id": str(customer_id),
            "p_order_id": str(payload["order_id"]),
            "p_order_item_id": str(payload["order_item_id"]),
            "p_request_type": payload["request_type"],
            "p_requested_quantity": payload["requested_quantity"],
            "p_reason": payload.get("reason"),
            "p_description": payload.get("description"),
        },
    ).execute()


def get_return_requests(customer_id: str, order_id: str | None = None):
    query = (
        supabase.table("return_requests")
        .select("*", count="exact")
        .eq("customer_id", str(customer_id))
    )
    if order_id is not None:
        order_result = execute_read_with_retry(
            lambda: (
                supabase.table("orders")
                .select("id")
                .eq("id", str(order_id))
                .eq("customer_id", str(customer_id))
                .limit(1)
            )
        )
        if not order_result.data:
            return None
        query = query.eq("order_id", str(order_id))
    return execute_read_with_retry(lambda: query.order("created_at", desc=True))
