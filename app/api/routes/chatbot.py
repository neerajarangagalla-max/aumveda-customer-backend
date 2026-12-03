import logging

from fastapi import APIRouter, HTTPException, Query

from app.services.customer.chatbot_service import (
    get_categories,
    get_faq,
    get_faqs,
    search_faqs as find_faqs,
)

router = APIRouter(
    prefix="/chatbot",
    tags=["Chatbot"],
)

logger = logging.getLogger(__name__)


# ============================================================
# FAQ Categories
# ============================================================

@router.get("/categories")
async def chatbot_categories():
    try:
        data = get_categories()

        return {
            "status": "success",
            "count": len(data),
            "data": data,
        }

    except Exception:
        logger.exception("FAQ category list failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve FAQ categories.",
        )


# ============================================================
# FAQs
# ============================================================

@router.get("/faqs")
async def chatbot_faqs(
    category_id: str | None = Query(default=None),
):
    try:
        data = get_faqs(category_id)

        return {
            "status": "success",
            "count": len(data),
            "data": data,
        }

    except Exception:
        logger.exception("FAQ list failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve FAQs.",
        )


# ============================================================
# FAQ Search
# ============================================================

@router.get("/search")
async def search_faqs(
    q: str = Query(..., min_length=1),
):
    try:
        matches = find_faqs(q)

        return {
            "status": "success",
            "query": q,
            "count": len(matches),
            "data": matches,
        }

    except Exception:
        logger.exception("FAQ search failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to search FAQs.",
        )


# ============================================================
# Single FAQ
# ============================================================

@router.get("/faqs/{faq_id}")
async def chatbot_faq(faq_id: str):
    try:
        data = get_faq(faq_id)
        if not data:
            raise HTTPException(
                status_code=404,
                detail="FAQ not found.",
            )

        return {
            "status": "success",
            "data": data,
        }

    except HTTPException:
        raise

    except Exception:
        logger.exception("FAQ lookup failed")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve FAQ.",
        )