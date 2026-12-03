from app.core.supabase import supabase_admin

CATEGORY_FIELDS = """
    id,
    parent_id,
    name,
    slug,
    description,
    image_url,
    is_active,
    home_sort_order,
    sort_order
"""
MAX_SUBCATEGORIES = 5


def list_categories():
    response = (
        supabase_admin.table("categories")
        .select(CATEGORY_FIELDS)
        .eq("is_active", True)
        .order("sort_order")
        .execute()
    )
    all_categories = response.data or []
    subcategories_by_parent = {}
    for item in all_categories:
        parent_id = item.get("parent_id")
        if parent_id:
            subcategories_by_parent.setdefault(str(parent_id), []).append(item)
    parents = []
    for item in all_categories:
        if item.get("parent_id") is not None:
            continue
        parent_id = str(item["id"])
        parents.append({
            **item,
            "subcategories": subcategories_by_parent.get(parent_id, [])[:MAX_SUBCATEGORIES],
        })
    return parents


def get_category(slug: str):
    response = (
        supabase_admin.table("categories")
        .select(CATEGORY_FIELDS)
        .eq("slug", slug)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    data = response.data or []
    if not data:
        return None
    category = data[0]
    children = (
        supabase_admin.table("categories")
        .select(CATEGORY_FIELDS)
        .eq("parent_id", category["id"])
        .eq("is_active", True)
        .order("sort_order")
        .execute()
    )
    category["subcategories"] = (children.data or [])[:MAX_SUBCATEGORIES]
    return category
