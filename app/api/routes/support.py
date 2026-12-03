from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user
from app.schemas.support import CreateSupportTicket, SupportReply
from app.services.customer.support_service import (
    add_reply,
    create_ticket as create_customer_ticket,
    get_ticket,
    list_tickets,
)


router = APIRouter(
    prefix="/support",
    tags=["Support"],
)


@router.post("/tickets")
def create_ticket(
    payload: CreateSupportTicket,
    current_user=Depends(get_current_user),
):
    customer_id = str(current_user.id)

    try:
        ticket, message = create_customer_ticket(
            customer_id, payload.model_dump()
        )
        if not ticket:
            raise HTTPException(
                status_code=500,
                detail="Unable to create support ticket",
            )

        return {
            "ticket": ticket,
            "message": message,
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to create support ticket",
        ) from exc


@router.get("/tickets")
def get_my_tickets(
    current_user=Depends(get_current_user),
):
    customer_id = str(current_user.id)

    try:
        return {
            "items": list_tickets(customer_id),
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve support tickets",
        ) from exc


@router.get("/tickets/{ticket_id}")
def get_my_ticket(
    ticket_id: str,
    current_user=Depends(get_current_user),
):
    customer_id = str(current_user.id)

    try:
        ticket, messages = get_ticket(customer_id, ticket_id)
        if not ticket:
            raise HTTPException(
                status_code=404,
                detail="Support ticket not found",
            )

        return {
            "ticket": ticket,
            "messages": messages,
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve support ticket",
        ) from exc


@router.post("/tickets/{ticket_id}/reply")
def reply_to_ticket(
    ticket_id: str,
    payload: SupportReply,
    current_user=Depends(get_current_user),
):
    customer_id = str(current_user.id)

    try:
        ticket, message = add_reply(
            customer_id, ticket_id, payload.message
        )
        if not ticket:
            raise HTTPException(
                status_code=404,
                detail="Support ticket not found",
            )

        if ticket["status"] == "closed":
            raise HTTPException(
                status_code=400,
                detail="This ticket is closed",
            )

        if not message:
            raise HTTPException(
                status_code=500,
                detail="Unable to send reply",
            )

        return message

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to send support reply",
        ) from exc