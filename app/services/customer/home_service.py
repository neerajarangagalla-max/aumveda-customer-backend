from datetime import datetime, timezone

from app.core.supabase import supabase


def load_categories_for_section(category_ids):
    return (
        supabase.table("categories")
        .select(
            "id,name,slug,description,image_url,parent_id,sort_order"
        )
        .in_("id", category_ids)
        .eq("is_active", True)
        .execute()
    ).data or []


def load_product_variants(product_ids):
    if not product_ids:
        return []
    return (
        supabase.table("product_variants")
        .select(
            "id,product_id,sku,name,price,compare_at_price,"
            "stock_quantity,attributes,is_active"
        )
        .in_("product_id", product_ids)
        .eq("is_active", True)
        .execute()
    ).data or []


def load_product_images(product_ids):
    if not product_ids:
        return []
    return (
        supabase.table("product_images")
        .select("id,product_id,image_url,alt_text,is_primary,sort_order")
        .in_("product_id", product_ids)
        .order("sort_order")
        .execute()
    ).data or []


def fetch_product_candidates(section, manual_ids):
    mode = section.get("selection_mode") or "manual"
    query = (
        supabase.table("products")
        .select(
            "id,name,slug,short_description,category_id,is_featured,"
            "average_rating,review_count,created_at"
        )
        .eq("status", "active")
    )
    if mode == "manual":
        if not manual_ids:
            return []
        query = query.in_("id", manual_ids)
    elif mode == "featured":
        query = query.eq("is_featured", True)
    elif mode == "category":
        category_id = section.get("category_id")
        if not category_id:
            return []
        category = (
            supabase.table("categories")
            .select("id")
            .eq("id", category_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        if not category.data:
            return []
        query = query.eq("category_id", category_id)
    elif mode not in ("discounted", "latest"):
        return []
    if mode == "manual":
        products = query.execute().data or []
        indexed = {str(item["id"]): item for item in products}
        return [
            indexed[str(item_id)]
            for item_id in manual_ids
            if str(item_id) in indexed
        ]
    return (
        query.order("created_at", desc=True)
        .limit(500)
        .execute()
        .data or []
    )


def fetch_home_configuration(platform: str, page: str, now):
    sections = (
        supabase.table("homepage_sections")
        .select("*")
        .eq("publish_status", "published")
        .eq("is_visible", True)
        .eq("platform", platform)
        .eq("page_key", page)
        .order("sort_order")
        .execute()
    ).data or []
    items = []
    if sections:
        items = (
            supabase.table("homepage_items")
            .select("*")
            .in_("section_id", [section["id"] for section in sections])
            .eq("publish_status", "published")
            .eq("is_visible", True)
            .order("sort_order")
            .execute()
        ).data or []
    settings = (
        supabase.table("homepage_settings")
        .select("setting_key,setting_value")
        .eq("is_active", True)
        .execute()
    ).data or []
    return sections, items, settings


def fetch_home_categories():
    return (
        supabase.table("categories")
        .select("id,name,slug,description,image_url,home_sort_order")
        .eq("show_on_home", True)
        .eq("is_active", True)
        .order("home_sort_order")
        .execute()
    ).data or []


def fetch_featured_products():
    return (
        supabase.table("products")
        .select(
            "id,name,slug,short_description,average_rating,review_count,"
            "product_variants(id,name,price,compare_at_price,stock_quantity,attributes),"
            "product_images(id,image_url,alt_text,is_primary,sort_order)"
        )
        .eq("is_featured", True)
        .eq("status", "active")
        .order("created_at", desc=False)
        .execute()
    ).data or []


def fetch_bundles():
    return (
        supabase.table("wellness_bundles")
        .select(
            "id,name,description,image_url,discount_percentage,"
            "wellness_bundle_items(id,product_id,quantity,sort_order)"
        )
        .eq("is_active", True)
        .order("created_at", desc=True)
        .execute()
    ).data or []


def fetch_hero_banner():
    now = datetime.now(timezone.utc).isoformat()
    return (
        supabase.table("banners")
        .select(
            "id,title,subtitle,description,image_url,mobile_image_url,"
            "video_url,target_type,target_id,target_url,sort_order,metadata,"
            "starts_at,ends_at"
        )
        .eq("platform", "web")
        .eq("placement", "hero")
        .eq("is_visible", True)
        .eq("publish_status", "published")
        .or_(f"starts_at.is.null,starts_at.lte.{now}")
        .or_(f"ends_at.is.null,ends_at.gt.{now}")
        .order("sort_order", desc=False)
        .order("created_at", desc=False)
        .limit(1)
        .execute()
    ).data or []


def get_active_web_banners(placement: str):
    now = datetime.now(timezone.utc).isoformat()
    return (
        supabase.table("banners")
        .select(
            "id,title,subtitle,description,image_url,target_type,target_id,"
            "target_url,sort_order,metadata,starts_at,ends_at"
        )
        .eq("platform", "web")
        .eq("placement", placement)
        .eq("is_visible", True)
        .eq("publish_status", "published")
        .or_(f"starts_at.is.null,starts_at.lte.{now}")
        .or_(f"ends_at.is.null,ends_at.gt.{now}")
        .order("sort_order", desc=False)
        .order("created_at", desc=False)
        .execute()
    ).data or []


def fetch_concern_categories():
    return (
        supabase.table("categories")
        .select("id,name,slug,image_url,parent_id")
        .eq("is_active", True)
        .execute()
    ).data or []


def fetch_concern_sales():
    return (
        supabase.table("order_items")
        .select(
            "quantity,order:orders!inner(id,status),"
            "product:products!inner(id,category:categories!inner("
            "id,name,slug,image_url,parent_id,is_active))"
        )
        .eq("status", "delivered")
        .eq("order.status", "delivered")
        .eq("product.category.is_active", True)
        .execute()
    ).data or []


def fetch_home_coupons(placement: str):
    now = datetime.now(timezone.utc).isoformat()
    return (
        supabase.table("coupons")
        .select(
            "id,code,description,discount_type,discount_value,min_order_value,"
            "max_discount_amount,starts_at,expires_at,first_order_only,"
            "display_locations"
        )
        .eq("is_active", True)
        .contains("display_locations", [placement])
        .lte("starts_at", now)
        .gt("expires_at", now)
        .order("created_at", desc=True)
        .execute()
    ).data or []


def fetch_new_arrivals():
    return (
        supabase.table("products")
        .select(
            "id,name,slug,short_description,average_rating,review_count,"
            "created_at,product_variants(id,name,price,compare_at_price,"
            "stock_quantity,attributes),product_images(id,image_url,alt_text,"
            "is_primary,sort_order)"
        )
        .eq("status", "active")
        .order("created_at", desc=True)
        .limit(10)
        .execute()
    ).data or []


def fetch_banners(platform: str, placement: str, with_categories=False):
    now = datetime.now(timezone.utc).isoformat()
    fields = (
        "id,category_id,title,subtitle,image_url,mobile_image_url,target_type,"
        "target_id,target_url,sort_order,metadata,starts_at,ends_at,"
        "categories(id,name,slug)"
        if with_categories else "*"
    )
    query = (
        supabase.table("banners")
        .select(fields)
        .eq("platform", platform)
        .eq("placement", placement)
        .eq("is_visible", True)
        .eq("publish_status", "published")
        .or_(f"starts_at.is.null,starts_at.lte.{now}")
        .or_(f"ends_at.is.null,ends_at.gt.{now}")
        .order("sort_order", desc=False)
    )
    if with_categories:
        query = query.order("created_at", desc=False)
    return query.execute().data or []


def fetch_category_campaigns():
    return (
        supabase.table("category_campaigns")
        .select(
            "id,title,image_url,category_id,sort_order,categories(id,name,slug)"
        )
        .eq("is_active", True)
        .order("sort_order")
        .execute()
    ).data or []
