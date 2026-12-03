import logging
from typing import Any

from fastapi import HTTPException, status

from app.core.supabase import supabase

logger = logging.getLogger(__name__)


def validate_access_token(access_token: str):
    return supabase.auth.get_user(access_token)


def get_customer_profile(user_id: str):
    return (
        supabase.table("profiles")
        .select("id,role,is_active")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )


def get_or_create_cart(customer_id: str) -> dict[str, Any]:
    response = (
        supabase.table("carts")
        .select("id,customer_id,created_at,updated_at")
        .eq("customer_id", customer_id)
        .limit(1)
        .execute()
    )
    carts = response.data or []
    if carts:
        return carts[0]
    try:
        inserted = (
            supabase.table("carts")
            .insert({"customer_id": customer_id})
            .select("id,customer_id,created_at,updated_at")
            .execute()
        )
        created = inserted.data or []
        if created:
            return created[0]
    except Exception:
        logger.info("Cart creation raced with another request; retrying cart lookup.")
    retry = (
        supabase.table("carts")
        .select("id,customer_id,created_at,updated_at")
        .eq("customer_id", customer_id)
        .limit(1)
        .execute()
    )
    carts = retry.data or []
    if carts:
        return carts[0]
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Unable to create customer cart.",
    )


def get_cart_items(cart_id: str) -> list[dict[str, Any]]:
    response = (
        supabase.table("cart_items")
        .select(
            """
            id, cart_id, variant_id, quantity, created_at, updated_at,
            product_variants(
                id, product_id, name, price, compare_at_price,
                stock_quantity, is_active,
                products(
                    id, name, slug, short_description, status,
                    average_rating, review_count,
                    product_images(id,image_url,alt_text,sort_order,is_primary)
                )
            )
            """
        )
        .eq("cart_id", cart_id)
        .order("created_at")
        .execute()
    )
    return response.data or []


def get_primary_image(product: dict[str, Any] | None) -> str | None:
    if not product:
        return None
    images = product.get("product_images") or []
    if not images:
        return None
    images = sorted(
        images,
        key=lambda image: (
            not image.get("is_primary", False),
            image.get("sort_order") or 9999,
        ),
    )
    return images[0].get("image_url")


def build_cart_response(cart: dict[str, Any]) -> dict[str, Any]:
    formatted_items = []
    subtotal = 0.0
    total_quantity = 0
    for item in get_cart_items(cart["id"]):
        variant = item.get("product_variants") or {}
        product = variant.get("products") or {}
        quantity = int(item.get("quantity") or 0)
        price = float(variant.get("price") or 0)
        compare_at_price = variant.get("compare_at_price")
        if compare_at_price is not None:
            compare_at_price = float(compare_at_price)
        line_total = price * quantity
        subtotal += line_total
        total_quantity += quantity
        formatted_items.append({
            "id": item.get("id"),
            "cart_id": item.get("cart_id"),
            "variant_id": item.get("variant_id"),
            "quantity": quantity,
            "product": {
                "id": product.get("id"),
                "name": product.get("name"),
                "slug": product.get("slug"),
                "short_description": product.get("short_description"),
                "image": get_primary_image(product),
                "rating": product.get("average_rating"),
                "review_count": product.get("review_count"),
            },
            "variant": {
                "id": variant.get("id"),
                "name": variant.get("name"),
                "price": price,
                "compare_at_price": compare_at_price,
                "stock_quantity": int(variant.get("stock_quantity") or 0),
                "is_active": variant.get("is_active", False),
            },
            "line_total": line_total,
        })
    return {
        "id": cart.get("id"),
        "customer_id": cart.get("customer_id"),
        "items": formatted_items,
        "item_count": len(formatted_items),
        "total_quantity": total_quantity,
        "subtotal": subtotal,
        "created_at": cart.get("created_at"),
        "updated_at": cart.get("updated_at"),
    }


def get_active_variant(variant_id: str):
    response = (
        supabase.table("product_variants")
        .select(
            "id,product_id,name,price,compare_at_price,stock_quantity,"
            "is_active,products(id,name,slug,status)"
        )
        .eq("id", variant_id)
        .limit(1)
        .execute()
    )
    variants = response.data or []
    if not variants:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product variant not found.",
        )
    variant = variants[0]
    if not variant.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This product variant is no longer available.",
        )
    product = variant.get("products") or {}
    if product.get("status") != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This product is no longer available.",
        )
    return variant


def get_cart_count(customer_id: str):
    carts = (
        supabase.table("carts")
        .select("id")
        .eq("customer_id", customer_id)
        .limit(1)
        .execute()
    ).data or []
    if not carts:
        return 0, 0
    items = (
        supabase.table("cart_items")
        .select("quantity")
        .eq("cart_id", carts[0]["id"])
        .execute()
    ).data or []
    return len(items), sum(int(item.get("quantity") or 0) for item in items)


def get_item(cart_id: str, item_id: str, fields: str):
    return (
        supabase.table("cart_items")
        .select(fields)
        .eq("id", item_id)
        .eq("cart_id", cart_id)
        .limit(1)
        .execute()
    )


def get_variant_cart_item(cart_id: str, variant_id: str):
    return (
        supabase.table("cart_items")
        .select("id,quantity")
        .eq("cart_id", cart_id)
        .eq("variant_id", variant_id)
        .limit(1)
        .execute()
    )


def set_item_quantity(item_id: str, cart_id: str, quantity: int):
    return (
        supabase.table("cart_items")
        .update({"quantity": quantity})
        .eq("id", item_id)
        .eq("cart_id", cart_id)
        .execute()
    )


def insert_item(cart_id: str, variant_id: str, quantity: int):
    return (
        supabase.table("cart_items")
        .insert({"cart_id": cart_id, "variant_id": variant_id, "quantity": quantity})
        .execute()
    )


def delete_item(item_id: str, cart_id: str):
    return (
        supabase.table("cart_items")
        .delete()
        .eq("id", item_id)
        .eq("cart_id", cart_id)
        .execute()
    )


def clear_items(cart_id: str):
    return supabase.table("cart_items").delete().eq("cart_id", cart_id).execute()


def get_cart_for_customer(customer_id: str):
    return build_cart_response(get_or_create_cart(customer_id))


def add_cart_item(customer_id: str, variant_id: str, quantity: int):
    variant = get_active_variant(variant_id)
    stock_quantity = int(variant.get("stock_quantity") or 0)
    if stock_quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This product is out of stock.",
        )
    cart = get_or_create_cart(customer_id)
    cart_id = cart["id"]
    existing = get_variant_cart_item(cart_id, variant_id).data or []
    if existing:
        item = existing[0]
        new_quantity = int(item.get("quantity") or 0) + quantity
        if new_quantity > stock_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only {stock_quantity} unit(s) are currently available.",
            )
        set_item_quantity(item["id"], cart_id, new_quantity)
    else:
        if quantity > stock_quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Only {stock_quantity} unit(s) are currently available.",
            )
        try:
            insert_item(cart_id, variant_id, quantity)
        except Exception:
            retry_items = get_variant_cart_item(cart_id, variant_id).data or []
            if not retry_items:
                raise
            item = retry_items[0]
            new_quantity = int(item.get("quantity") or 0) + quantity
            if new_quantity > stock_quantity:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Only {stock_quantity} unit(s) are currently available.",
                )
            set_item_quantity(item["id"], cart_id, new_quantity)
    return build_cart_response(cart)


def update_customer_cart_item(
    customer_id: str,
    item_id: str,
    quantity: int,
):
    cart = get_or_create_cart(customer_id)
    cart_id = cart["id"]
    items = get_item(
        cart_id, item_id, "id,cart_id,variant_id,quantity"
    ).data or []
    if not items:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )
    variant = get_active_variant(items[0]["variant_id"])
    stock_quantity = int(variant.get("stock_quantity") or 0)
    if quantity > stock_quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only {stock_quantity} unit(s) are currently available.",
        )
    set_item_quantity(item_id, cart_id, quantity)
    return build_cart_response(cart)


def delete_customer_cart_item(customer_id: str, item_id: str):
    cart = get_or_create_cart(customer_id)
    cart_id = cart["id"]
    if not get_item(cart_id, item_id, "id").data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cart item not found.",
        )
    delete_item(item_id, cart_id)
    return build_cart_response(cart)


def clear_customer_cart(customer_id: str):
    cart = get_or_create_cart(customer_id)
    clear_items(cart["id"])
    return build_cart_response(cart)
