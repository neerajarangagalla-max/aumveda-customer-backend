from app.core.config import settings
from app.core.supabase import supabase_admin, supabase_auth


def register(email: str, password: str, full_name: str):
    response = supabase_auth.auth.sign_up({
        "email": email,
        "password": password,
        "options": {"data": {"full_name": full_name}},
    })
    if response.user:
        (
            supabase_admin.table("profiles")
            .upsert(
                {
                    "id": str(response.user.id),
                    "email": str(email).lower().strip(),
                    "full_name": full_name,
                    "role": "customer",
                },
                on_conflict="id",
            )
            .execute()
        )
    return response


def login(email: str, password: str):
    return supabase_auth.auth.sign_in_with_password({
        "email": email,
        "password": password,
    })


def refresh(refresh_token: str):
    return supabase_auth.auth.refresh_session({"refresh_token": refresh_token})


def get_profile(user_id: str):
    response = (
        supabase_admin.table("profiles")
        .select("*")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    return rows[0] if rows else {}


def request_password_reset(email: str):
    redirect_url = settings.mobile_reset_url.strip()
    if not redirect_url:
        raise RuntimeError(
            "Customer mobile reset URL is not configured."
        )

    return supabase_auth.auth.reset_password_for_email(
        email,
        {"redirect_to": redirect_url},
    )


def reset_password(access_token: str, password: str):
    auth_response = supabase_auth.auth.get_user(access_token)
    user = auth_response.user if auth_response else None
    if user:
        supabase_admin.auth.admin.update_user_by_id(
            user.id,
            {"password": password},
        )
    return user
