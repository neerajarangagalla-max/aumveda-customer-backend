from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin

from app.schemas.support import SupportReply, SupportTicketUpdate


from app.services.admin import support_service as _admin_service

router = APIRouter(
    prefix="/admin/support",
    tags=["Admin Support"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("/summary")
def get_support_summary():
    return _admin_service.get_support_summary()


@router.get("/tickets")
def get_support_tickets(
    search: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    category: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    return _admin_service.get_support_tickets(search, status, priority, category, limit, offset)


@router.get("/tickets/{ticket_id}")
def get_support_ticket(ticket_id: str):
    return _admin_service.get_support_ticket(ticket_id)


@router.patch("/tickets/{ticket_id}")
def update_support_ticket(
    ticket_id: str,
    payload: SupportTicketUpdate,
):
    return _admin_service.update_support_ticket(ticket_id, payload)


@router.post("/tickets/{ticket_id}/reply")
def admin_reply(
    ticket_id: str,
    payload: SupportReply,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.admin_reply(ticket_id, payload, current_admin)
