import logging
import time
from decimal import Decimal

import httpx
from fastapi import HTTPException, status

from app.core.supabase import supabase

logger = logging.getLogger(__name__)


def validate_access_token(token: str):
    return supabase.auth.get_user(token)


def get_customer_profile(user_id: str):
    return (
        supabase.table("profiles")
        .select("id,role,is_active")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )


def get_customer_cart_subtotal(customer_id: str) -> Decimal:
    carts = (
        supabase.table("carts")
        .select("id")
        .eq("customer_id", customer_id)
        .order("updated_at", desc=True)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    ).data or []
    if not carts:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Your cart is empty.")
    items = (
        supabase.table("cart_items")
        .select("variant_id,quantity")
        .eq("cart_id", carts[0]["id"])
        .execute()
    ).data or []
    if not items:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Your cart is empty.")
    variant_ids = list({item.get("variant_id") for item in items if item.get("variant_id")})
    if not variant_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your cart contains an unavailable product.",
        )
    variants = (
        supabase.table("product_variants")
        .select("id,price")
        .in_("id", variant_ids)
        .execute()
    ).data or []
    prices = {
        str(row["id"]): Decimal(str(row["price"]))
        for row in variants if row.get("price") is not None
    }
    subtotal = Decimal("0")
    for item in items:
        price = prices.get(str(item.get("variant_id") or ""))
        quantity = item.get("quantity")
        if not price or not isinstance(quantity, int) or quantity <= 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Your cart contains an unavailable product.",
            )
        subtotal += price * quantity
    return subtotal.quantize(Decimal("0.01"))


def validate_coupon_rpc(customer_id: str, code: str, placement: str,
                        variant_id: str | None, quantity: int | None,
                        subtotal: Decimal | None = None):
    if variant_id:
        return supabase.rpc(
            "validate_customer_buy_now_coupon",
            {
                "p_customer_id": customer_id,
                "p_coupon_code": code,
                "p_coupon_placement": placement,
                "p_variant_id": variant_id,
                "p_quantity": quantity,
            },
        ).execute()
    if subtotal is None:
        subtotal = get_customer_cart_subtotal(customer_id)
    return supabase.rpc(
        "validate_customer_coupon",
        {
            "p_customer_id": customer_id,
            "p_coupon_code": code,
            "p_coupon_placement": placement,
            "p_subtotal": str(subtotal),
            "p_exclude_order_id": None,
        },
    ).execute()


def list_available_coupons(placement: str):
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    return (
        supabase.table("coupons")
        .select(
            "id,code,description,discount_type,discount_value,"
            "min_order_value,max_discount_amount,starts_at,expires_at,"
            "first_order_only,display_locations"
        )
        .eq("is_active", True)
        .contains("display_locations", [placement])
        .lte("starts_at", now)
        .gt("expires_at", now)
        .order("created_at", desc=True)
        .limit(100)
        .execute()
    ).data or []


def create_order_rpc(customer_id: str, payload: dict):
    return supabase.rpc(
        "create_customer_order",
        {
            "p_customer_id": customer_id,
            "p_address_id": str(payload["address_id"]),
            "p_payment_method": payload["payment_method"],
            "p_coupon_code": payload.get("coupon_code"),
            "p_coupon_placement": payload.get("coupon_placement"),
        },
    ).execute()


def create_buy_now_order_rpc(customer_id: str, payload: dict):
    coupon_code = payload.get("coupon_code")
    name = "create_buy_now_order_with_coupon" if coupon_code else "create_buy_now_order"
    params: dict[str, object] = {
        "p_customer_id": customer_id,
        "p_address_id": str(payload["address_id"]),
        "p_variant_id": str(payload["variant_id"]),
        "p_quantity": payload["quantity"],
        "p_payment_method": "cod",
    }
    if coupon_code:
        params.update({
            "p_coupon_code": coupon_code,
            "p_coupon_placement": payload.get("coupon_placement"),
        })
    return supabase.rpc(name, params).execute()


def get_order_by_id(order_id: str, customer_id: str):
    return (
        supabase.table("orders")
        .select("*")
        .eq("id", order_id)
        .eq("customer_id", customer_id)
        .limit(1)
        .execute()
    )


def get_order_list(customer_id: str):
    orders = (
        supabase.table("orders")
        .select("*")
        .eq("customer_id", customer_id)
        .order("created_at", desc=True)
        .execute()
    ).data or []
    if not orders:
        return []
    ids = [order["id"] for order in orders]
    items = (
        supabase.table("order_items").select("*").in_("order_id", ids).execute()
    ).data or []
    product_ids = list({item["product_id"] for item in items if item.get("product_id")})
    variant_ids = list({item["variant_id"] for item in items if item.get("variant_id")})
    products = (
        supabase.table("products").select("*").in_("id", product_ids).execute().data or []
        if product_ids else []
    )
    variants = (
        supabase.table("product_variants").select("*").in_("id", variant_ids).execute().data or []
        if variant_ids else []
    )
    images = (
        supabase.table("product_images").select("*").in_("product_id", product_ids).execute().data or []
        if product_ids else []
    )
    by_image = {}
    for image in images:
        by_image.setdefault(str(image.get("product_id")), []).append(image)
    for product in products:
        product_images = by_image.get(str(product["id"]), [])
        product["product_images"] = product_images
        primary = next((image for image in product_images if image.get("is_primary")), None)
        if primary:
            product["image_url"] = primary.get("image_url") or primary.get("url")
    products_by_id = {product["id"]: product for product in products}
    variants_by_id = {variant["id"]: variant for variant in variants}
    items_by_order = {}
    for item in items:
        item["product"] = products_by_id.get(item.get("product_id"))
        item["variant"] = variants_by_id.get(item.get("variant_id"))
        items_by_order.setdefault(item["order_id"], []).append(item)
    for order in orders:
        order["items"] = items_by_order.get(order["id"], [])
    return orders


def execute_supabase_read(query, retries=3):
    for attempt in range(retries):
        try:
            return query.execute()
        except (httpx.ReadError, httpx.ConnectError, httpx.TimeoutException):
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (2 ** attempt))


def get_buy_again(customer_id: str):
    orders = (
        supabase.table("orders")
        .select("id, created_at")
        .eq("customer_id", customer_id)
        .eq("status", "delivered")
        .order("created_at", desc=True)
        .execute()
    ).data or []
    if not orders:
        return []
    order_ids = [order["id"] for order in orders]
    items = (
        supabase.table("order_items")
        .select(
            "id, order_id, product_id, variant_id, product_name, variant_name, "
            "quantity, unit_price, total_price, created_at"
        )
        .in_("order_id", order_ids)
        .execute()
    ).data or []
    if not items:
        return []
    product_ids = list({item["product_id"] for item in items if item.get("product_id")})
    variant_ids = list({item["variant_id"] for item in items if item.get("variant_id")})
    products = (
        supabase.table("products").select("*").in_("id", product_ids).execute().data or []
        if product_ids else []
    )
    variants = (
        supabase.table("product_variants").select("*").in_("id", variant_ids).execute().data or []
        if variant_ids else []
    )
    images = (
        supabase.table("product_images").select("*").in_("product_id", product_ids).execute().data or []
        if product_ids else []
    )
    by_image = {}
    for image in images:
        by_image.setdefault(str(image.get("product_id")), []).append(image)
    for product in products:
        product_images = by_image.get(str(product["id"]), [])
        product["product_images"] = product_images
        primary = next((image for image in product_images if image.get("is_primary")), None)
        selected = primary or (product_images[0] if product_images else None)
        if selected:
            product["image_url"] = selected.get("image_url") or selected.get("url")
    products_by_id = {str(product["id"]): product for product in products}
    variants_by_id = {str(variant["id"]): variant for variant in variants}
    records = {}
    for item in items:
        product_id = item.get("product_id")
        if not product_id:
            continue
        product = products_by_id.get(str(product_id))
        if not product:
            continue
        variant = variants_by_id.get(str(item.get("variant_id")))
        key = f"{product_id}:{item.get('variant_id') or 'default'}"
        if key not in records:
            records[key] = {
                "product": product,
                "variant": variant,
                "last_purchased_at": item.get("created_at"),
                "last_order_id": item.get("order_id"),
                "total_quantity_purchased": 0,
                "purchase_count": 0,
                "last_purchase_price": item.get("unit_price"),
            }
        records[key]["total_quantity_purchased"] += item.get("quantity") or 0
        records[key]["purchase_count"] += 1
    return sorted(
        records.values(),
        key=lambda item: item.get("last_purchased_at") or "",
        reverse=True,
    )


def get_invoice_data(order_id: str, customer_id: str):
    order = execute_supabase_read(
        supabase.table("orders")
        .select(
            "id,order_number,customer_id,status,payment_method,payment_status,"
            "currency,subtotal,shipping,discount,coupon_code,tax,total_amount,created_at"
        )
        .eq("id", order_id)
        .eq("customer_id", customer_id)
        .limit(1)
    )
    if not order.data:
        return None, []
    items = execute_supabase_read(
        supabase.table("order_items")
        .select("id,product_name,variant_name,quantity,unit_price,total_price")
        .eq("order_id", order_id)
    )
    return order.data[0], items.data or []


def get_order_detail(order_id: str, customer_id: str):
    response = execute_supabase_read(
        supabase.table("orders")
        .select(
            "id,order_number,customer_id,shipping_address_id,shipping_address,"
            "billing_address,status,payment_method,payment_status,currency,subtotal,"
            "shipping,discount,coupon_code,tax,total_amount,customer_notes,created_at,updated_at"
        )
        .eq("id", order_id)
        .eq("customer_id", customer_id)
        .limit(1)
    )
    if not response.data:
        return None
    order = response.data[0]
    items = execute_supabase_read(
        supabase.table("order_items").select("*").eq("order_id", order_id)
    ).data or []
    product_ids = list({item["product_id"] for item in items if item.get("product_id")})
    variant_ids = list({item["variant_id"] for item in items if item.get("variant_id")})
    products = (
        execute_supabase_read(
            supabase.table("products").select("*, product_images(*)").in_("id", product_ids)
        ).data or []
        if product_ids else []
    )
    variants = (
        execute_supabase_read(
            supabase.table("product_variants").select("*").in_("id", variant_ids)
        ).data or []
        if variant_ids else []
    )
    products_by_id = {str(product["id"]): product for product in products}
    variants_by_id = {str(variant["id"]): variant for variant in variants}
    for item in items:
        product = products_by_id.get(str(item.get("product_id")))
        if product:
            images = product.get("product_images") or []
            primary = next((image for image in images if image.get("is_primary") is True), None)
            selected = primary or (images[0] if images else None)
            image_url = selected.get("image_url") if selected else None
            product["image_url"] = image_url
            item["image_url"] = image_url
        else:
            item["image_url"] = None
        item["product"] = product
        item["variant"] = variants_by_id.get(str(item.get("variant_id")))
    order["items"] = items
    return order


def create_admin_order_notification(order: dict):
    try:
        admins = (
            supabase.table("profiles")
            .select("id")
            .eq("role", "admin")
            .eq("is_active", True)
            .execute()
        ).data or []
        if not admins:
            logger.warning("No active admin accounts found for order notification.")
            return
        order_id = order.get("id")
        order_number = order.get("order_number") or str(order_id)
        notifications = [{
            "recipient_id": admin["id"],
            "recipient_role": "admin",
            "title": "New Order Received",
            "message": f"New order {order_number} has been placed.",
            "notification_type": "new_order",
            "reference_type": "order",
            "reference_id": order_id,
            "is_read": False,
        } for admin in admins]
        if notifications:
            supabase.table("notifications").insert(notifications).execute()
            logger.info("Admin order notification created for order %s", order_number)
    except Exception:
        logger.exception("Failed to create admin notification for new order.")


def get_created_order(order_id: str):
    return (
        supabase.table("orders")
        .select("*")
        .eq("id", order_id)
        .limit(1)
        .execute()
    )
