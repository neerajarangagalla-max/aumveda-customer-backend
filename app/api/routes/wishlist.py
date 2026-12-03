
import logging

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user
from app.services.customer.wishlist_service import (
    add_to_wishlist as _add_to_wishlist,
    get_customer_wishlist as _get_customer_wishlist,
    is_product_in_wishlist as _is_product_in_wishlist,
    remove_from_wishlist as _remove_from_wishlist,
)

router = APIRouter(
    prefix="/wishlist",
    tags=["Wishlist"],
)

logger = logging.getLogger(__name__)

@router.get("")
async def get_wishlist(user=Depends(get_current_user)):
    try:
        products = _get_customer_wishlist(user.id)

        return {
            "status": "success",
            "count": len(products),
            "data": products,
        }

    except Exception:
        logger.exception("Wishlist retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve wishlist.",
        )


@router.post("/{product_id}")
async def add_product_to_wishlist(
    product_id: str,
    user=Depends(get_current_user),
):
    try:
        item = _add_to_wishlist(user.id, product_id)

        if item is None:
            raise HTTPException(
                status_code=500,
                detail="Unable to add product to wishlist.",
            )

        return {
            "status": "success",
            "message": "Product added to wishlist",
            "data": item,
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Adding wishlist item failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to add product to wishlist.",
        )


@router.delete("/{product_id}")
async def delete_product_from_wishlist(
    product_id: str,
    user=Depends(get_current_user),
):
    try:
        removed = _remove_from_wishlist(user.id, product_id)

        return {
            "status": "success",
            "message": (
                "Product removed from wishlist"
                if removed
                else "Product was not in wishlist"
            ),
            "data": {
                "removed": removed,
                "product_id": product_id,
            },
        }

    except Exception:
        logger.exception("Removing wishlist item failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to remove product from wishlist.",
        )


@router.get("/{product_id}/status")
async def get_wishlist_status(
    product_id: str,
    user=Depends(get_current_user),
):
    try:
        wishlisted = _is_product_in_wishlist(
            user.id,
            product_id,
        )

        return {
            "status": "success",
            "data": {
                "product_id": product_id,
                "wishlisted": wishlisted,
            },
        }

    except Exception:
        logger.exception("Wishlist status lookup failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve wishlist status.",
        )
