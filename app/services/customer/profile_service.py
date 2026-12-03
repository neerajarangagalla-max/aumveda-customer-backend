from app.core.supabase import supabase_admin


def _get_profile(user_id: str):
    response = (
        supabase_admin.table("profiles")
        .select("*")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    data = response.data or []
    return data[0] if data else None


def _get_customer_profile(user_id: str):
    response = (
        supabase_admin.table("customer_profiles")
        .select("date_of_birth, gender, marketing_opt_in")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    data = response.data or []
    return data[0] if data else {}


def get_complete_profile(user_id: str):
    profile = _get_profile(user_id)
    if profile is None:
        return None
    customer_profile = _get_customer_profile(user_id)
    return {
        **profile,
        "date_of_birth": customer_profile.get("date_of_birth"),
        "gender": customer_profile.get("gender"),
        "marketing_opt_in": bool(customer_profile.get("marketing_opt_in", False)),
    }


def update_profile(user_id: str, payload: dict):
    if not payload:
        return _get_profile(user_id)
    response = (
        supabase_admin.table("profiles")
        .update(payload)
        .eq("id", user_id)
        .execute()
    )
    data = response.data or []
    return data[0] if data else _get_profile(user_id)


def update_customer_profile(user_id: str, payload: dict):
    return (
        supabase_admin.table("customer_profiles")
        .upsert(
            {"user_id": user_id, **payload},
            on_conflict="user_id",
        )
        .execute()
    )
