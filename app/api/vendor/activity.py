from fastapi import APIRouter, Depends, Query

from app.dependencies.vendor_permissions import resolve_vendor_permissions
from app.dependencies.vendor import get_approved_vendor
from app.services.activity_service import get_activity_feed


router = APIRouter(
    prefix="/activity",
    tags=["Vendor Activity"],
)


@router.get("")
def list_vendor_activity(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    vendor_context=Depends(get_approved_vendor),
):
    return get_activity_feed(
        vendor_id=vendor_context["vendor_id"],
        permissions=resolve_vendor_permissions(vendor_context),
        limit=limit,
        offset=offset,
    )
