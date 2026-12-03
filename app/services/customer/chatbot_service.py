from app.core.supabase import supabase_admin

FAQ_FIELDS = """
    id,
    category_id,
    question,
    answer,
    keywords,
    priority,
    sort_order
"""


def get_categories():
    response = (
        supabase_admin.table("faq_categories")
        .select("id,name,slug,description,sort_order")
        .eq("is_active", True)
        .order("sort_order")
        .execute()
    )
    return response.data or []


def get_faqs(category_id: str | None = None):
    query = (
        supabase_admin.table("faqs")
        .select(FAQ_FIELDS)
        .eq("is_active", True)
    )
    if category_id:
        query = query.eq("category_id", category_id)
    return (
        query.order("priority", desc=True)
        .order("sort_order")
        .execute()
        .data or []
    )


def search_faqs(query: str):
    search_text = query.strip().lower()
    faqs = (
        supabase_admin.table("faqs")
        .select(FAQ_FIELDS)
        .eq("is_active", True)
        .order("priority", desc=True)
        .order("sort_order")
        .execute()
        .data or []
    )
    matches = []
    search_words = set(search_text.split())
    for faq in faqs:
        question = (faq.get("question") or "").lower()
        keywords = faq.get("keywords") or []
        if isinstance(keywords, str):
            keywords = [word.strip().lower() for word in keywords.split(",")]
        else:
            keywords = [str(word).lower() for word in keywords]
        if search_text in question or any(search_text in word for word in keywords):
            matches.append(faq)
            continue
        if search_words.intersection(set(question.split())):
            matches.append(faq)
    return matches[:10]


def get_faq(faq_id: str):
    response = (
        supabase_admin.table("faqs")
        .select(FAQ_FIELDS)
        .eq("id", faq_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
    )
    data = response.data or []
    return data[0] if data else None
