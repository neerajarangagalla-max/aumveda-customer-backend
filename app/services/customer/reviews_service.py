import logging
import time
from uuid import uuid4

import httpx

from app.core.supabase import supabase, supabase_admin
from app.services.vendor.product_image_service import PRODUCT_IMAGE_BUCKET

logger = logging.getLogger(__name__)


class ReviewServiceError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _remove_image(storage_path: str):
    try:
        supabase_admin.storage.from_(PRODUCT_IMAGE_BUCKET).remove([storage_path])
    except Exception:
        logger.exception("Could not clean up review image %s", storage_path)


def create_review(
    customer_id: str,
    payload: dict,
    image: tuple[bytes, str, str] | None = None,
):
    product_id = str(payload["product_id"])
    if not supabase.table("products").select("id").eq(
        "id", product_id
    ).limit(1).execute().data:
        raise ReviewServiceError("product_not_found")

    orders = (
        supabase.table("orders")
        .select("id")
        .eq("customer_id", str(customer_id))
        .eq("status", "delivered")
        .execute()
        .data or []
    )
    order_ids = [order["id"] for order in orders]
    if not order_ids:
        raise ReviewServiceError("purchase_required")

    query = (
        supabase.table("order_items")
        .select("id, product_id, order_id")
        .in_("order_id", order_ids)
        .eq("product_id", product_id)
    )
    if payload.get("order_item_id"):
        query = query.eq("id", str(payload["order_item_id"]))
    purchased = query.limit(1).execute()
    if not purchased.data:
        logger.warning(
            "Review purchase check failed: customer_id=%s, product_id=%s, order_ids=%s",
            customer_id, product_id, order_ids,
        )
        raise ReviewServiceError("matching_purchase_required")

    order_item_id = purchased.data[0]["id"]
    existing = (
        supabase.table("product_reviews")
        .select("id")
        .eq("customer_id", customer_id)
        .eq("order_item_id", order_item_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise ReviewServiceError("duplicate_review")

    image_url = None
    storage_path = None
    try:
        if image:
            image_bytes, content_type, extension = image
            storage_path = f"reviews/{uuid4().hex}{extension}"
            try:
                supabase_admin.storage.from_(PRODUCT_IMAGE_BUCKET).upload(
                    storage_path,
                    image_bytes,
                    file_options={"content-type": content_type, "upsert": "false"},
                )
                public_url = supabase_admin.storage.from_(
                    PRODUCT_IMAGE_BUCKET
                ).get_public_url(storage_path)
                if isinstance(public_url, dict):
                    image_url = public_url.get("publicUrl") or public_url.get("public_url")
                else:
                    image_url = str(public_url)
                if not image_url:
                    raise RuntimeError("Supabase did not return a public review image URL.")
            except Exception as exc:
                _remove_image(storage_path)
                storage_path = None
                raise ReviewServiceError("image_upload_failed") from exc

        review_data = {
            "product_id": product_id,
            "customer_id": customer_id,
            "order_item_id": order_item_id,
            "rating": payload["rating"],
            "title": payload["title"].strip() if payload.get("title") else None,
            "review_text": (
                payload["review_text"].strip() if payload.get("review_text") else None
            ),
            "image_url": image_url,
            "status": "approved",
        }
        result = supabase.table("product_reviews").insert(review_data).execute()
        if not result.data:
            raise ReviewServiceError("review_save_failed")
        return result.data[0]
    except Exception:
        if storage_path:
            _remove_image(storage_path)
        raise


def get_product_reviews(product_id: str):
    return (
        supabase.table("product_reviews")
        .select("id, product_id, rating, title, review_text, image_url, created_at")
        .eq("product_id", str(product_id))
        .order("created_at", desc=True)
        .execute()
    ).data or []


def _execute_read(query, retries=3):
    for attempt in range(retries):
        try:
            return query.execute()
        except (
            httpx.ReadError,
            httpx.ConnectError,
            httpx.TimeoutException,
        ):
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (2 ** attempt))


def get_order_reviews(customer_id: str, order_id: str):
    order = _execute_read(
        supabase.table("orders")
        .select("id")
        .eq("id", str(order_id))
        .eq("customer_id", str(customer_id))
        .limit(1)
    )
    if not order.data:
        return None
    items = _execute_read(
        supabase.table("order_items").select("id").eq("order_id", str(order_id))
    )
    item_ids = [
        str(item["id"]) for item in items.data or [] if item.get("id")
    ]
    if not item_ids:
        return []
    reviews = _execute_read(
        supabase.table("product_reviews")
        .select(
            "id, order_item_id, product_id, rating, title, review_text, "
            "image_url, created_at"
        )
        .eq("customer_id", str(customer_id))
        .in_("order_item_id", item_ids)
        .order("created_at", desc=True)
    )
    return reviews.data or []
