from datetime import datetime, timezone

from app.core.supabase import supabase


PRODUCT_LIST_FIELDS = """
    id, vendor_id, category_id, name, slug, short_description, status,
    is_featured, average_rating, review_count,
    product_images(image_url, alt_text, sort_order, is_primary),
    product_variants(id, name, price, compare_at_price, stock_quantity,
        attributes, is_active)
"""
RECENT_PRODUCT_FIELDS = """
    product_id, viewed_at,
    products(
        id, vendor_id, category_id, name, slug, short_description, status,
        is_featured, average_rating, review_count,
        product_images(image_url, alt_text, sort_order, is_primary),
        product_variants(id, name, price, compare_at_price, stock_quantity,
            attributes, is_active)
    )
"""


def _format_product(product: dict, include_description: bool = False):
    images = sorted(
        product.get("product_images") or [],
        key=lambda image: (
            not image.get("is_primary", False),
            image.get("sort_order") or 9999,
        ),
    )
    variants = [
        variant for variant in (product.get("product_variants") or [])
        if variant.get("is_active", False)
    ]
    variant = next(
        (
            item for item in variants
            if (item.get("attributes") or {}).get("is_default") is True
        ),
        variants[0] if variants else None,
    )
    stock = (variant.get("stock_quantity") or 0) if variant else 0
    result = {
        "id": product.get("id"),
        "vendor_id": product.get("vendor_id"),
        "category_id": product.get("category_id"),
        "name": product.get("name"),
        "slug": product.get("slug"),
        "short_description": product.get("short_description"),
        "image": images[0].get("image_url") if images else None,
        "price": variant.get("price") if variant else None,
        "compare_at_price": variant.get("compare_at_price") if variant else None,
        "rating": product.get("average_rating"),
        "review_count": product.get("review_count"),
        "is_featured": product.get("is_featured", False),
        "variant_id": variant.get("id") if variant else None,
        "variant_name": variant.get("name") if variant else None,
        "stock_quantity": stock,
        "in_stock": stock > 0,
    }
    if include_description:
        result["description"] = product.get("description")
    return result


def get_active_product_rows(limit: int, offset: int, category_id=None, subcategory_id=None):
    query = (
        supabase.table("products")
        .select(PRODUCT_LIST_FIELDS, count="none")
        .eq("status", "active")
    )
    if subcategory_id:
        query = query.eq("category_id", subcategory_id)
    elif category_id:
        children = (
            supabase.table("categories")
            .select("id")
            .eq("parent_id", category_id)
            .eq("is_active", True)
            .execute()
        )
        query = query.in_(
            "category_id",
            [category_id] + [item["id"] for item in children.data or []],
        )
    response = (
        query.order("name")
        .range(offset, offset + limit - 1)
        .execute()
    )
    return [_format_product(item, include_description=True) for item in response.data or []]


def validate_category_selection(category_id=None, subcategory_id=None):
    if subcategory_id:
        response = (
            supabase.table("categories")
            .select("id, parent_id, is_active")
            .eq("id", subcategory_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        if not rows:
            return "subcategory_not_found"
        selected = rows[0]
        if not selected.get("parent_id"):
            return "not_subcategory"
        if category_id and selected["parent_id"] != category_id:
            return "subcategory_parent_mismatch"
    elif category_id:
        response = (
            supabase.table("categories")
            .select("id,is_active")
            .eq("id", category_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        if not response.data:
            return "category_not_found"
    return None


def list_categories():
    return (
        supabase.table("categories")
        .select("id,name,parent_id")
        .eq("is_active", True)
        .order("name")
        .execute()
    ).data


def record_product_view(customer_id: str, product_id: str):
    response = (
        supabase.table("recently_viewed_products")
        .upsert(
            {
                "customer_id": customer_id,
                "product_id": product_id,
                "viewed_at": datetime.now(timezone.utc).isoformat(),
            },
            on_conflict="customer_id,product_id",
        )
        .execute()
    )
    return response.data[0] if response.data else None


def get_recently_viewed_products(customer_id: str, limit: int = 10):
    response = (
        supabase.table("recently_viewed_products")
        .select(RECENT_PRODUCT_FIELDS)
        .eq("customer_id", customer_id)
        .order("viewed_at", desc=True)
        .limit(limit)
        .execute()
    )
    result = []
    for item in response.data or []:
        product = item.get("products")
        if isinstance(product, list):
            product = product[0] if product else None
        if not product or product.get("status") != "active":
            continue
        formatted = _format_product(product)
        result.append({
            "id": formatted["id"],
            "vendor_id": formatted["vendor_id"],
            "category_id": formatted["category_id"],
            "name": formatted["name"],
            "slug": formatted["slug"],
            "short_description": formatted["short_description"],
            "image": formatted["image"],
            "price": formatted["price"],
            "compare_at_price": formatted["compare_at_price"],
            "rating": formatted["rating"],
            "review_count": formatted["review_count"],
            "is_featured": formatted["is_featured"],
            "variant_id": formatted["variant_id"],
            "variant_name": formatted["variant_name"],
            "stock_quantity": formatted["stock_quantity"],
            "in_stock": formatted["in_stock"],
            "viewed_at": item.get("viewed_at"),
        })
    return result


def get_active_product(product_id: str):
    response = (
        supabase.table("products")
        .select("id")
        .eq("id", product_id)
        .eq("status", "active")
        .limit(1)
        .execute()
    )
    return bool(response.data)


def get_product_by_slug(slug: str):
    return (
        supabase.table("products")
        .select("*, product_images(*), product_variants(*)")
        .eq("slug", slug)
        .eq("status", "active")
        .single()
        .execute()
    ).data
