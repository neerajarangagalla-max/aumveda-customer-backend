
import logging

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user
from app.schemas.profile import ProfileUpdate
from app.services.customer.profile_service import (
    get_complete_profile,
    update_customer_profile,
    update_profile,
)

router = APIRouter(prefix="/profile", tags=["Profile"])
logger = logging.getLogger(__name__)


@router.get("")
async def profile(user=Depends(get_current_user)):
    try:
        data = get_complete_profile(user.id)

        if data is None:
            raise HTTPException(
                status_code=404,
                detail="Profile not found.",
            )

        return {
            "status": "success",
            "data": data,
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Profile retrieval failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve profile.",
        )



@router.patch("")
async def update(
    payload: ProfileUpdate,
    user=Depends(get_current_user),
):
    try:
        update_data = payload.model_dump(exclude_unset=True, mode="json")

        # Keep both name fields consistent when either is provided.
        if "name" in update_data:
            update_data["full_name"] = update_data.pop("name")

        customer_profile_fields = {
            "date_of_birth",
            "gender",
            "marketing_opt_in",
        }
        customer_profile_data = {
            key: update_data.pop(key)
            for key in customer_profile_fields
            if key in update_data
        }

        updated_profile = update_profile(user.id, update_data)

        if updated_profile is None:
            raise HTTPException(
                status_code=404,
                detail="Profile not found.",
            )

        if customer_profile_data:
            update_customer_profile(user.id, customer_profile_data)

        data = get_complete_profile(user.id)

        return {
            "status": "success",
            "data": data,
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Profile update failed")
        raise HTTPException(
            status_code=500,
            detail="Unable to update profile.",
        )
