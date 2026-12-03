from app.core.supabase import supabase


def check_database_connection() -> int:
    response = (
        supabase
        .table("categories")
        .select("id")
        .limit(1)
        .execute()
    )
    return len(response.data or [])
