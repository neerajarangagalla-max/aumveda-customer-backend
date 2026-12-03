from fastapi import APIRouter, Depends, Query

from app.core.security import get_current_admin
from app.services.activity_service import get_activity_feed


router = APIRouter(
    prefix="/admin/activity",
    tags=["Admin Activity"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("")
def list_admin_activity(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return get_activity_feed(limit=limit, offset=offset)
