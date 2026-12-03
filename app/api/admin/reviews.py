import logging

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin


logger = logging.getLogger(__name__)

from app.services.admin import reviews_service as _admin_service

router = APIRouter(
    prefix="/admin/reviews",
    tags=["Admin Reviews"],
    dependencies=[Depends(get_current_admin)],
)


def _enrich_reviews(reviews: list[dict]) -> list[dict]:
    return _admin_service._enrich_reviews(reviews)


@router.get("")
def list_reviews(
    product_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_reviews(product_id, limit, offset)


@router.get("/{review_id}")
def get_review(review_id: str):
    return _admin_service.get_review(review_id)


@router.delete("/{review_id}")
def delete_review(review_id: str):
    return _admin_service.delete_review(review_id)
