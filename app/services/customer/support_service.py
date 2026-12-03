from secrets import token_hex

from app.core.supabase import supabase_admin


def create_ticket(customer_id: str, payload: dict):
    ticket_result = (
        supabase_admin.table("support_tickets")
        .insert({
            "ticket_number": f"TKT-{token_hex(4).upper()}",
            "customer_id": customer_id,
            "order_id": payload.get("order_id"),
            "subject": payload["subject"],
            "category": payload["category"],
            "priority": payload["priority"],
            "status": "open",
        })
        .execute()
    )
    if not ticket_result.data:
        return None, None
    ticket = ticket_result.data[0]
    message_result = (
        supabase_admin.table("support_messages")
        .insert({
            "ticket_id": ticket["id"],
            "sender_type": "customer",
            "sender_id": customer_id,
            "message": payload["message"],
        })
        .execute()
    )
    return ticket, message_result.data[0] if message_result.data else None


def list_tickets(customer_id: str):
    return (
        supabase_admin.table("support_tickets")
        .select("*")
        .eq("customer_id", customer_id)
        .order("created_at", desc=True)
        .execute()
    ).data or []


def get_ticket(customer_id: str, ticket_id: str):
    ticket = (
        supabase_admin.table("support_tickets")
        .select("*")
        .eq("id", ticket_id)
        .eq("customer_id", customer_id)
        .maybe_single()
        .execute()
    ).data
    if not ticket:
        return None, []
    messages = (
        supabase_admin.table("support_messages")
        .select("*")
        .eq("ticket_id", ticket_id)
        .order("created_at")
        .execute()
    ).data or []
    return ticket, messages


def add_reply(customer_id: str, ticket_id: str, message: str):
    ticket = (
        supabase_admin.table("support_tickets")
        .select("id,status")
        .eq("id", ticket_id)
        .eq("customer_id", customer_id)
        .maybe_single()
        .execute()
    ).data
    if not ticket:
        return None, None
    if ticket["status"] == "closed":
        return ticket, None
    result = (
        supabase_admin.table("support_messages")
        .insert({
            "ticket_id": ticket_id,
            "sender_type": "customer",
            "sender_id": customer_id,
            "message": message,
        })
        .execute()
    )
    return ticket, result.data[0] if result.data else None
