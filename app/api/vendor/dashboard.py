
from fastapi import APIRouter, Depends

from app.dependencies.vendor import (
    get_vendor_owner,
)

from app.services.vendor.dashboard_service import (
    get_vendor_dashboard,
)


router = APIRouter(
    prefix="/dashboard",
    tags=["Vendor Dashboard"],
)


# ============================================================
# VENDOR DASHBOARD
#
# OWNER-ONLY ACCESS POLICY
#
# This response includes financial fields. Staff
# access must use a separately authorized,
# sanitized dashboard response.
# ============================================================

@router.get("")
def vendor_dashboard(
    vendor_context=Depends(
        get_vendor_owner
    ),
):
    return get_vendor_dashboard(
        vendor_context["vendor_id"]
    )
