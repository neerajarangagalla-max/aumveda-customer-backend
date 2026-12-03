import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.api.routes.orders import get_current_customer_id
from app.services.customer_notifications import create_customer_notification
from app.services.customer.returns_service import (
    create_return_request as submit_return_request,
    get_return_requests,
)

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/returns",
    tags=["Returns"],
)


class CreateReturnRequest(BaseModel):
    order_id: UUID
    order_item_id: UUID
    request_type: Literal["return", "replacement"] = "return"
    requested_quantity: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_return_request(
    payload: CreateReturnRequest,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        result = submit_return_request(
            customer_id, payload.model_dump()
        )

        data = result.data if result else None

        if not isinstance(data, dict):
            logger.error("Unexpected response from create_customer_return_request.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to create return request.",
            )

        error_code = data.get("error")

        if error_code:
            error_statuses = {
                "order_not_found": status.HTTP_404_NOT_FOUND,
                "item_not_found": status.HTTP_404_NOT_FOUND,
                "order_not_delivered": status.HTTP_400_BAD_REQUEST,
                "item_not_delivered": status.HTTP_400_BAD_REQUEST,
                "invalid_quantity": status.HTTP_400_BAD_REQUEST,
                "invalid_request_type": status.HTTP_400_BAD_REQUEST,
                "quantity_exceeded": status.HTTP_400_BAD_REQUEST,
            }

            raise HTTPException(
                status_code=error_statuses.get(
                    error_code,
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                ),
                detail=data.get(
                    "message",
                    "Unable to create return request.",
                ),
            )

        return_request = data.get("return_request")
        request_label = (
            "exchange"
            if payload.request_type == "replacement"
            else "return"
        )
        create_customer_notification(
            customer_id=customer_id,
            title=f"{request_label.title()} request submitted",
            message=f"Your {request_label} request has been submitted.",
            notification_type=f"{request_label}_request_submitted",
            reference_type="return_request",
            reference_id=(
                str(return_request.get("id"))
                if isinstance(return_request, dict)
                and return_request.get("id")
                else None
            ),
        )

        return {
            "message": data.get(
                "message",
                "Return request submitted successfully.",
            ),
            "return_request": data.get("return_request"),
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Failed to create return request")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create return request.",
        ) from exc

@router.get("")
def get_customer_return_requests(
    order_id: UUID | None = Query(default=None),
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        result = get_return_requests(
            customer_id, str(order_id) if order_id is not None else None
        )
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Order not found.",
            )

        items = result.data or []

        return {
            "items": items,
            "total": result.count if result.count is not None else len(items),
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Failed to retrieve customer return requests")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve return requests.",
        ) from exc
