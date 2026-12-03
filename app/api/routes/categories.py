import logging

from fastapi import APIRouter, HTTPException

from app.services.customer.categories_service import get_category, list_categories

router = APIRouter(
    prefix="/categories",
    tags=["Categories"],
)

logger = logging.getLogger(__name__)

@router.get("")
async def categories():
    try:
        parents = list_categories()

        return {
            "status": "success",
            "count": len(parents),
            "data": parents,
        }

    except Exception:
        logger.exception("Category list failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve categories.",
        )


@router.get("/{slug}")
async def category(slug: str):
    try:
        selected_category = get_category(slug)
        if not selected_category:
            raise HTTPException(
                status_code=404,
                detail="Category not found.",
            )

        return {
            "status": "success",
            "data": selected_category,
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("Category lookup failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve category.",
        )