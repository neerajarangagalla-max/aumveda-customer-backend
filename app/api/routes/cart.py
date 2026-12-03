import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.services.customer.cart_service import (
    add_cart_item as add_customer_cart_item,
    build_cart_response,
    clear_customer_cart,
    delete_customer_cart_item,
    get_active_variant,
    get_cart_count as load_cart_count,
    get_cart_for_customer,
    get_cart_items,
    get_customer_profile,
    get_or_create_cart,
    get_primary_image,
    update_customer_cart_item,
    validate_access_token,
)

router = APIRouter(prefix="/cart", tags=["Cart"])
logger = logging.getLogger(__name__)
security = HTTPBearer(auto_error=False)


class AddCartItemRequest(BaseModel):
    variant_id: UUID
    quantity: int = Field(default=1, ge=1)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=1)


def get_current_customer_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        auth_response = validate_access_token(credentials.credentials)
        user = getattr(auth_response, "user", None)
        user_id = getattr(user, "id", None)
    except Exception:
        logger.exception("Supabase access token validation failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        response = get_customer_profile(user_id)
    except Exception:
        logger.exception("Failed to load customer profile")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to verify customer profile.",
        )
    profiles = response.data or []
    if not profiles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer profile not found. Please sign in again.",
        )
    profile = profiles[0]
    if profile.get("role") != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not a customer account.",
        )
    if profile.get("is_active") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer account is inactive.",
        )
    return user_id


@router.get("")
def get_cart(customer_id: str = Depends(get_current_customer_id)):
    try:
        return {"status": "success", "data": get_cart_for_customer(customer_id)}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to load cart")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load cart.",
        )


@router.get("/count")
def get_cart_count(customer_id: str = Depends(get_current_customer_id)):
    try:
        item_count, total_quantity = load_cart_count(customer_id)
        return {
            "status": "success",
            "data": {
                "item_count": item_count,
                "total_quantity": total_quantity,
            },
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to load cart count")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load cart count.",
        )


@router.post("/items")
def add_cart_item(
    payload: AddCartItemRequest,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        data = add_customer_cart_item(
            customer_id, str(payload.variant_id), payload.quantity
        )
        return {
            "status": "success",
            "message": "Product added to cart.",
            "data": data,
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to add item to cart")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add item to cart.",
        )


@router.patch("/items/{item_id}")
def update_cart_item(
    item_id: UUID,
    payload: UpdateCartItemRequest,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        data = update_customer_cart_item(
            customer_id, str(item_id), payload.quantity
        )
        return {
            "status": "success",
            "message": "Cart item updated.",
            "data": data,
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to update cart item")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update cart item.",
        )


@router.delete("/items/{item_id}")
def delete_cart_item(
    item_id: UUID,
    customer_id: str = Depends(get_current_customer_id),
):
    try:
        data = delete_customer_cart_item(customer_id, str(item_id))
        return {
            "status": "success",
            "message": "Cart item removed.",
            "data": data,
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to delete cart item")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete cart item.",
        )


@router.delete("")
def clear_cart(customer_id: str = Depends(get_current_customer_id)):
    try:
        data = clear_customer_cart(customer_id)
        return {"status": "success", "message": "Cart cleared.", "data": data}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to clear cart")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to clear cart.",
        )
