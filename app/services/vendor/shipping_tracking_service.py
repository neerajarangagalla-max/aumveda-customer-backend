
import logging
from uuid import UUID

from fastapi import HTTPException

from app.core.supabase import supabase_admin
from app.services.activity_service import (
    record_order_status,
    record_vendor_activity,
)


logger = logging.getLogger(__name__)


def _uuid(value, field):
    try:
        return str(UUID(str(value)))
    except (
        TypeError,
        ValueError,
        AttributeError,
    ):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field}.",
        )


def advance_vendor_shipment(
    vendor_id: str,
    shipment_id: str,
    new_status: str,
    vendor_context: dict,
    courier_name: str | None = None,
    tracking_number: str | None = None,
):
    """
    Advance a vendor-owned shipment using the
    existing atomic PostgreSQL RPC.

    Allowed transitions:

    ready -> shipped
    shipped -> in_transit
    in_transit -> out_for_delivery
    out_for_delivery -> delivered

    awb_number is the authoritative tracking ID.

    The existing tracking_number RPC parameter is
    retained for compatibility with the database
    function, not as an independent identifier.
    """

    vendor_id = _uuid(
        vendor_id,
        "vendor ID",
    )

    shipment_id = _uuid(
        shipment_id,
        "shipment ID",
    )

    new_status = str(
        new_status or ""
    ).strip().lower()

    transitions = {
        "ready": "shipped",
        "shipped": "in_transit",
        "in_transit": "out_for_delivery",
        "out_for_delivery": "delivered",
    }

    if new_status not in transitions.values():
        raise HTTPException(
            status_code=400,
            detail="Unsupported shipping status.",
        )

    # --------------------------------------------------------
    # VERIFY SHIPMENT OWNERSHIP
    # --------------------------------------------------------

    try:
        response = (
            supabase_admin
            .table("shipments")
            .select(
                "id,order_id,vendor_id,status,"
                "courier_name,tracking_number,awb_number"
            )
            .eq("id", shipment_id)
            .eq("vendor_id", vendor_id)
            .limit(1)
            .execute()
        )

    except Exception as exc:
        logger.exception(
            "Unable to load vendor shipment"
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to load shipment.",
        ) from exc

    rows = response.data or []

    if not rows:
        raise HTTPException(
            status_code=404,
            detail="Shipment not found.",
        )

    shipment = rows[0]
    current_status = shipment["status"]

    try:
        shipment_items = (
            supabase_admin.table("shipment_items")
            .select("order_item_id")
            .eq("shipment_id", shipment_id)
            .execute()
            .data
            or []
        )
        order_item_ids = [
            str(item["order_item_id"])
            for item in shipment_items
            if item.get("order_item_id")
        ]
        linked_order_items = (
            supabase_admin.table("order_items")
            .select("id,order_id,status,product_name")
            .eq("vendor_id", vendor_id)
            .in_("id", order_item_ids)
            .execute()
            .data
            if order_item_ids
            else []
        )
    except Exception as exc:
        logger.exception("Unable to load shipment order items")
        raise HTTPException(
            status_code=503,
            detail="Unable to verify shipment order items.",
        ) from exc

    # --------------------------------------------------------
    # VERIFY TRANSITION
    # --------------------------------------------------------

    if (
        transitions.get(current_status)
        != new_status
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Invalid shipment transition from "
                f"{current_status} to {new_status}."
            ),
        )

    # --------------------------------------------------------
    # DISPATCH
    # --------------------------------------------------------

    if new_status == "shipped":
        courier_name = (
            courier_name or ""
        ).strip()

        supplied_tracking = (
            tracking_number or ""
        ).strip()

        awb_number = (
            shipment.get("awb_number") or ""
        ).strip()

        if not (
            3 <= len(awb_number) <= 200
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Shipment has no valid AWB. "
                    "Refresh before dispatch."
                ),
            )

        # Old clients may still send tracking_number.
        # Never allow it to differ from the AWB.
        if (
            supplied_tracking
            and supplied_tracking != awb_number
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    "Tracking number must match "
                    "the shipment AWB."
                ),
            )

        # Existing PostgreSQL RPC expects
        # p_tracking_number. Pass the canonical AWB.
        tracking_number = awb_number

        if not (
            2 <= len(courier_name) <= 150
        ):
            raise HTTPException(
                status_code=400,
                detail="Enter a valid courier name.",
            )

    # --------------------------------------------------------
    # ATOMIC DATABASE UPDATE
    # --------------------------------------------------------

    try:
        response = (
            supabase_admin
            .rpc(
                "vendor_advance_shipment_atomic",
                {
                    "p_vendor_id": vendor_id,
                    "p_shipment_id": shipment_id,
                    "p_new_status": new_status,
                    "p_courier_name": courier_name,
                    "p_tracking_number": tracking_number,
                },
            )
            .execute()
        )

    except Exception as exc:
        logger.exception(
            "Atomic shipment update failed"
        )

        raise HTTPException(
            status_code=409,
            detail=(
                "Shipment update could not be "
                "completed. Refresh shipment "
                "details and verify its "
                "current status."
            ),
        ) from exc

    result = response.data

    if isinstance(result, list):
        result = (
            result[0]
            if result
            else None
        )

    if not isinstance(result, dict):
        raise HTTPException(
            status_code=500,
            detail=(
                "Unexpected shipment update response."
            ),
        )

    if new_status not in {"shipped", "delivered"}:
        record_vendor_activity(
            vendor_context,
            activity_type="shipment_status_changed",
            entity_type="shipment",
            entity_id=shipment_id,
            old_value={"status": current_status},
            new_value={"status": new_status},
            metadata={"entity_name": "Shipment"},
        )
    if new_status in {"shipped", "delivered"}:
        admin_notification_sent = False
        for item in linked_order_items or []:
            previous_item_status = str(item.get("status") or "")
            if previous_item_status == new_status:
                continue
            role = str(
                (vendor_context.get("membership") or {}).get("member_role")
                or "staff"
            )
            record_order_status(
                order_id=str(item.get("order_id") or shipment["order_id"]),
                status=new_status,
                changed_by=str(vendor_context["user_id"]),
                previous_status=previous_item_status,
                actor_type=(
                    "vendor" if role.lower() == "owner" else "vendor_staff"
                ),
                actor_role=role,
                vendor_id=vendor_id,
                order_item_id=str(item["id"]),
                notes=f"Shipment status changed to {new_status}.",
                notify_admins=not admin_notification_sent,
                actor_name=str(
                    (vendor_context.get("profile") or {}).get("full_name")
                    or getattr(vendor_context.get("user"), "email", "")
                    or "Unknown user"
                ),
                vendor_name=str(
                    (vendor_context.get("vendor") or {}).get("business_name")
                    or (vendor_context.get("vendor") or {}).get("legal_name")
                    or "Unknown business"
                ),
                entity_name=(
                    f"{len(linked_order_items or [])} order items"
                    if len(linked_order_items or []) > 1
                    else str(item.get("product_name") or "Order item")
                ),
            )
            admin_notification_sent = True

    # --------------------------------------------------------
    # RETURN THE LATEST SHIPMENT
    # --------------------------------------------------------

    try:
        saved = (
            supabase_admin
            .table("shipments")
            .select("*")
            .eq("id", shipment_id)
            .eq("vendor_id", vendor_id)
            .single()
            .execute()
        )

    except Exception:
        logger.exception(
            "Shipment updated but could not "
            "be reloaded"
        )

        return {
            **result,
            "shipment": None,
        }

    return {
        **result,
        "shipment": saved.data,
    }
