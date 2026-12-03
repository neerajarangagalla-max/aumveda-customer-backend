import logging

from fastapi import APIRouter, HTTPException, Depends

from app.core.security import get_current_user
from app.services.customer.products_service import (
    get_active_product,
    get_active_product_rows,
    get_product_by_slug as load_product_by_slug,
    get_recently_viewed_products,
    list_categories,
    record_product_view,
    validate_category_selection,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/products",
    tags=["Products"]
)


# Compatibility router for the Customer Web contract.
# It reuses the existing recently-viewed helpers above; no second
# recently-viewed business-logic implementation is introduced.
recently_viewed_router = APIRouter(
    prefix="/recently-viewed",
    tags=["Recently Viewed"],
)


# ============================================================
# GET ALL ACTIVE PRODUCTS
# ============================================================

@router.get("")
def get_products(
    limit: int = 20,
    offset: int = 0,
    category_id: str | None = None,
    subcategory_id: str | None = None,
):

    try:

        validation_error = validate_category_selection(
            category_id, subcategory_id
        )
        validation_errors = {
            "subcategory_not_found": (404, "Subcategory not found."),
            "not_subcategory": (400, "The selected category is not a subcategory."),
            "subcategory_parent_mismatch": (
                400, "Subcategory does not belong to this category."
            ),
            "category_not_found": (404, "Category not found."),
        }
        if validation_error:
            code, detail = validation_errors[validation_error]
            raise HTTPException(status_code=code, detail=detail)

        # Keep the page size within reasonable limits.
        limit = max(1, min(limit, 50))
        offset = max(0, offset)

        return get_active_product_rows(limit, offset, category_id, subcategory_id)

    except HTTPException:
        raise

    except Exception:
        logger.exception("Products API failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve products.",
        )


# ============================================================
# GET CATEGORIES
# ============================================================

@router.get("/categories")
def get_categories():

    try:

        return list_categories()

    except Exception:

        logger.exception("Categories API failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve categories.",
        )


# ============================================================
# GET RECENTLY VIEWED PRODUCTS
# IMPORTANT: Keep this BEFORE /{slug}
# ============================================================

@router.get("/recently-viewed")
def recently_viewed_products(
    limit: int = 10,
    user=Depends(get_current_user),
):

    try:

        limit = max(1, min(limit, 20))

        products = get_recently_viewed_products(
            customer_id=str(user.id),
            limit=limit,
        )

        return {
            "status": "success",
            "data": products,
        }

    except HTTPException:
        raise

    except Exception:

        logger.exception(
            "Unable to retrieve recently viewed products"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve recently viewed products.",
        )


# ============================================================
# CUSTOMER WEB COMPATIBILITY: RECENTLY VIEWED
# ============================================================

@recently_viewed_router.get("")
def get_recently_viewed_compat(
    limit: int = 10,
    user=Depends(get_current_user),
):
    try:
        limit = max(1, min(limit, 20))
        products = get_recently_viewed_products(
            customer_id=str(user.id),
            limit=limit,
        )
        return {
            "status": "success",
            "count": len(products),
            "data": products,
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unable to retrieve recently viewed products")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve recently viewed products.",
        )


@recently_viewed_router.post("/{product_id}")
def record_recently_viewed_compat(
    product_id: str,
    user=Depends(get_current_user),
):
    try:
        if not get_active_product(product_id):
            raise HTTPException(
                status_code=404,
                detail="Product not found.",
            )

        result = record_product_view(
            customer_id=str(user.id),
            product_id=product_id,
        )

        return {
            "status": "success",
            "message": "Product view recorded.",
            "data": result,
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Unable to record recently viewed product")
        raise HTTPException(
            status_code=500,
            detail="Unable to record product view.",
        )


# ============================================================
# GET PRODUCT BY SLUG
# ============================================================

@router.get("/{slug}")
def get_product_by_slug(slug: str):

    try:

        product = load_product_by_slug(slug)
        if not product:

            raise HTTPException(
                status_code=404,
                detail="Product not found"
            )

        return product

    except HTTPException:
        raise

    except Exception:

        logger.exception("Unable to retrieve product by slug")

        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )


# ============================================================
# RECORD RECENTLY VIEWED PRODUCT
# ============================================================

@router.post("/{product_id}/view")
def track_product_view(
    product_id: str,
    user=Depends(get_current_user),
):

    try:

        # Check whether the product exists and is active.
        if not get_active_product(product_id):

            raise HTTPException(
                status_code=404,
                detail="Product not found.",
            )

        # Record the product view.
        result = record_product_view(
            customer_id=str(user.id),
            product_id=product_id,
        )

        return {
            "status": "success",
            "message": "Product view recorded.",
            "data": result,
        }

    except HTTPException:
        raise

    except Exception:

        logger.exception("Unable to record product view")

        raise HTTPException(
            status_code=500,
            detail="Unable to record product view.",
        )