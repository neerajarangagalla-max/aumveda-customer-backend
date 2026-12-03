import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin
from app.core.supabase import supabase

logger = logging.getLogger(__name__)



def _enrich_reviews(reviews: list[dict]) -> list[dict]:
    customer_ids = sorted({
        str(review["customer_id"])
        for review in reviews
        if review.get("customer_id")
    })
    product_ids = sorted({
        str(review["product_id"])
        for review in reviews
        if review.get("product_id")
    })

    customers_by_id = {}
    if customer_ids:
        customers_result = (
            supabase.table("profiles")
            .select("id, full_name")
            .in_("id", customer_ids)
            .execute()
        )
        customers_by_id = {
            str(customer["id"]): customer
            for customer in customers_result.data or []
            if customer.get("id")
        }

    products_by_id = {}
    images_by_product_id = {}
    if product_ids:
        products_result = (
            supabase.table("products")
            .select("id, name")
            .in_("id", product_ids)
            .execute()
        )
        products_by_id = {
            str(product["id"]): product
            for product in products_result.data or []
            if product.get("id")
        }

        images_result = (
            supabase.table("product_images")
            .select("product_id, image_url, is_primary, sort_order")
            .in_("product_id", product_ids)
            .order("sort_order")
            .execute()
        )
        for image in images_result.data or []:
            if image.get("product_id"):
                images_by_product_id.setdefault(
                    str(image["product_id"]),
                    [],
                ).append(image)

    for review in reviews:
        customer = customers_by_id.get(
            str(review.get("customer_id") or "")
        ) or {}
        product_id = str(review.get("product_id") or "")
        product = products_by_id.get(product_id) or {}
        product_images = images_by_product_id.get(product_id, [])
        primary_image = next(
            (
                image
                for image in product_images
                if image.get("is_primary") and image.get("image_url")
            ),
            None,
        )
        if primary_image is None:
            primary_image = next(
                (
                    image
                    for image in product_images
                    if image.get("image_url")
                ),
                None,
            )

        review["customer_name"] = (
            customer.get("full_name")
        )
        review["product_name"] = product.get("name")
        review["product_image_url"] = (
            primary_image.get("image_url")
            if primary_image
            else None
        )

    return reviews


def list_reviews(
    product_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    try:
        query = supabase.table("product_reviews").select("*", count="exact")

        if product_id:
            query = query.eq("product_id", product_id)

        result = (
            query.order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )
        reviews = _enrich_reviews(result.data or [])

        return {
            "items": reviews,
            "total": result.count or 0,
            "limit": limit,
            "offset": offset,
        }
    except Exception as exc:
        logger.exception("Unable to retrieve admin product reviews")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve product reviews",
        ) from exc


def get_review(review_id: str):
    try:
        result = (
            supabase.table("product_reviews")
            .select("*")
            .eq("id", review_id)
            .maybe_single()
            .execute()
        )

        if not result.data:
            raise HTTPException(status_code=404, detail="Review not found")

        return _enrich_reviews([result.data])[0]
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception(
            "Unable to retrieve admin product review %s",
            review_id,
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve review",
        ) from exc


def delete_review(review_id: str):
    try:
        result = (
            supabase.table("product_reviews")
            .delete()
            .eq("id", review_id)
            .select("id")
            .execute()
        )

        if not result.data:
            raise HTTPException(status_code=404, detail="Review not found")

        return {
            "message": "Review deleted",
            "id": result.data[0]["id"],
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to delete review",
        ) from exc
