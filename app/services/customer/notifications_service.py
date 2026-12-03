from app.core.supabase import supabase


def list_notifications(customer_id: str, limit: int, offset: int):
    notifications = (
        supabase.table("notifications")
        .select(
            "id, title, message, notification_type, reference_type, "
            "reference_id, is_read, created_at",
            count="exact",
        )
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .order("created_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
    )
    unread = (
        supabase.table("notifications")
        .select("id", count="exact")
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .eq("is_read", False)
        .limit(1)
        .execute()
    )
    return notifications, unread


def mark_all_read(customer_id: str):
    return (
        supabase.table("notifications")
        .update({"is_read": True})
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .eq("is_read", False)
        .select("id")
        .execute()
    )


def mark_read(customer_id: str, notification_id: str):
    return (
        supabase.table("notifications")
        .update({"is_read": True})
        .eq("id", str(notification_id))
        .eq("recipient_id", str(customer_id))
        .eq("recipient_role", "customer")
        .select("id, is_read")
        .execute()
    )
