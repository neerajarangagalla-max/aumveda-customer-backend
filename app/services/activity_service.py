import logging
from typing import Any

from fastapi import HTTPException

from app.core.supabase import supabase_admin


logger = logging.getLogger(__name__)

VENDOR_ACTIVITY_PERMISSIONS = {
    "products.view": {
        "product_created",
        "product_updated",
        "product_submitted",
        "product_archived",
        "product_variant_created",
        "product_variant_updated",
        "product_variant_activated",
        "product_variant_deactivated",
    },
    "inventory.view": {
        "inventory_stock_updated",
    },
    "orders.view": {
        "order_item_status_changed",
    },
    "shipping.view": {
        "shipment_created",
        "shipment_status_changed",
    },
}


def _actor_from_vendor_context(
    vendor_context: dict[str, Any],
) -> dict[str, str]:
    membership = vendor_context["membership"]
    role = str(membership.get("member_role") or "").strip().lower()
    actor_id = str(vendor_context["user_id"])

    return {
        "actor_id": actor_id,
        "actor_type": "vendor" if role == "owner" else "vendor_staff",
        "actor_role": role,
        "vendor_id": str(vendor_context["vendor_id"]),
    }


def _notify_admins(
    *,
    actor_name: str,
    actor_role: str,
    vendor_name: str,
    activity_type: str,
    entity_name: str,
    reference_id: str | None,
) -> None:
    try:
        admins = (
            supabase_admin.table("profiles")
            .select("id")
            .eq("role", "admin")
            .eq("is_active", True)
            .execute()
            .data
            or []
        )
        notifications = [
            {
                "recipient_id": str(admin["id"]),
                "recipient_role": "admin",
                "title": f"Vendor activity: {activity_type.replace('_', ' ')}",
                "message": (
                    f"{actor_name} ({actor_role}) from {vendor_name} "
                    f"updated {entity_name}."
                ),
                "notification_type": "vendor_activity",
                "reference_type": "vendor_activity",
                "reference_id": reference_id,
                "is_read": False,
            }
            for admin in admins
            if admin.get("id")
        ]
        if notifications:
            supabase_admin.table("notifications").insert(
                notifications
            ).execute()
    except Exception:
        logger.exception("Unable to notify Admins about vendor activity")


def record_vendor_activity(
    vendor_context: dict[str, Any],
    *,
    activity_type: str,
    entity_type: str,
    entity_id: str | None,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    actor = _actor_from_vendor_context(vendor_context)
    profile = vendor_context.get("profile") or {}
    vendor = vendor_context.get("vendor") or {}
    actor_name = str(
        profile.get("full_name")
        or getattr(vendor_context.get("user"), "email", "")
        or "Unknown user"
    )
    vendor_name = str(
        vendor.get("business_name")
        or vendor.get("legal_name")
        or "Unknown business"
    )

    try:
        result = (
            supabase_admin.table("audit_activities")
            .insert({
                **actor,
                "activity_type": activity_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "old_value": old_value,
                "new_value": new_value,
                "metadata": metadata or {},
            })
            .execute()
        )
        rows = result.data or []
        if not rows:
            raise RuntimeError("Activity insert returned no row")
    except Exception as exc:
        logger.exception(
            "Unable to record vendor activity %s",
            activity_type,
        )
        raise HTTPException(
            status_code=503,
            detail=(
                "The action may have completed, but its activity "
                "could not be recorded. Contact support before retrying."
            ),
        ) from exc

    _notify_admins(
        actor_name=actor_name,
        actor_role=actor["actor_role"],
        vendor_name=vendor_name,
        activity_type=activity_type,
        entity_name=str(
            (metadata or {}).get("entity_name")
            or entity_type.replace("_", " ")
        ),
        reference_id=str(rows[0].get("id") or "") or None,
    )
    return rows[0]


def record_admin_activity(
    actor_id: str,
    *,
    activity_type: str,
    entity_type: str,
    entity_id: str,
    old_value: dict[str, Any] | None = None,
    new_value: dict[str, Any] | None = None,
) -> dict[str, Any]:
    try:
        result = (
            supabase_admin.table("audit_activities")
            .insert({
                "actor_id": actor_id,
                "actor_type": "admin",
                "actor_role": "admin",
                "vendor_id": None,
                "activity_type": activity_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "old_value": old_value,
                "new_value": new_value,
                "metadata": {},
            })
            .execute()
        )
        rows = result.data or []
        if not rows:
            raise RuntimeError("Activity insert returned no row")
        return rows[0]
    except Exception as exc:
        logger.exception("Unable to record Admin activity %s", activity_type)
        raise HTTPException(
            status_code=503,
            detail=(
                "The action may have completed, but its activity "
                "could not be recorded. Contact support before retrying."
            ),
        ) from exc


def record_order_status(
    *,
    order_id: str,
    status: str,
    changed_by: str,
    previous_status: str | None,
    actor_type: str,
    actor_role: str | None,
    vendor_id: str | None = None,
    order_item_id: str | None = None,
    notes: str | None = None,
    notify_admins: bool = False,
    actor_name: str | None = None,
    vendor_name: str | None = None,
    entity_name: str | None = None,
) -> dict[str, Any]:
    record = {
        "order_id": order_id,
        "status": status,
        "changed_by": changed_by,
        "notes": notes,
        "previous_status": previous_status,
        "actor_type": actor_type,
        "actor_role": actor_role,
        "vendor_id": vendor_id,
        "order_item_id": order_item_id,
    }

    try:
        result = (
            supabase_admin.table("order_status_history")
            .insert(record)
            .execute()
        )
        rows = result.data or []
        if not rows:
            raise RuntimeError("Order history insert returned no row")
    except Exception as exc:
        logger.exception("Unable to record order status history")
        raise HTTPException(
            status_code=503,
            detail=(
                "The order status may have changed, but its history "
                "could not be recorded. Contact support before retrying."
            ),
        ) from exc

    if notify_admins:
        _notify_admins(
            actor_name=actor_name or "Unknown user",
            actor_role=actor_role or "vendor staff",
            vendor_name=vendor_name or "Unknown business",
            activity_type="order_item_status_changed",
            entity_name=entity_name or "order item",
            reference_id=order_id,
        )
    return rows[0]


def _fetch_by_ids(
    table: str,
    columns: str,
    field: str,
    identifiers: set[str],
) -> list[dict[str, Any]]:
    if not identifiers:
        return []
    try:
        return (
            supabase_admin.table(table)
            .select(columns)
            .in_(field, sorted(identifiers))
            .execute()
            .data
            or []
        )
    except Exception as exc:
        logger.exception("Unable to resolve activity references")
        raise HTTPException(
            status_code=503,
            detail="Unable to resolve activity details.",
        ) from exc


def enrich_activity_rows(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    actor_ids = {
        str(row.get("actor_id") or row.get("changed_by"))
        for row in records
        if row.get("actor_id") or row.get("changed_by")
    }
    vendor_ids = {
        str(row["vendor_id"])
        for row in records
        if row.get("vendor_id")
    }
    product_ids = {
        str(row["entity_id"])
        for row in records
        if row.get("entity_type") == "product" and row.get("entity_id")
    }
    variant_ids = {
        str(row["entity_id"])
        for row in records
        if row.get("entity_type") == "product_variant" and row.get("entity_id")
    }
    order_ids = {
        str(row["entity_id"] if row.get("entity_type") == "order" else row.get("order_id"))
        for row in records
        if (
            (row.get("entity_type") == "order" and row.get("entity_id"))
            or row.get("order_id")
        )
    }
    order_item_ids = {
        str(row["order_item_id"])
        for row in records
        if row.get("order_item_id")
    }
    shipment_ids = {
        str(row["entity_id"])
        for row in records
        if row.get("entity_type") == "shipment" and row.get("entity_id")
    }

    profiles = _fetch_by_ids(
        "profiles", "id,full_name,role", "id", actor_ids
    )
    vendors = _fetch_by_ids(
        "vendors", "id,business_name,legal_name", "id", vendor_ids
    )
    products = _fetch_by_ids(
        "products", "id,name,vendor_id", "id", product_ids
    )
    variants = _fetch_by_ids(
        "product_variants", "id,name,product_id", "id", variant_ids
    )
    shipments = _fetch_by_ids(
        "shipments", "id,order_id,vendor_id", "id", shipment_ids
    )
    order_ids.update(
        str(row["order_id"])
        for row in shipments
        if row.get("order_id")
    )
    orders = _fetch_by_ids(
        "orders", "id,order_number", "id", order_ids
    )
    order_items = _fetch_by_ids(
        "order_items",
        "id,order_id,vendor_id,product_name,variant_name",
        "id",
        order_item_ids,
    )
    order_items.extend(
        _fetch_by_ids(
            "order_items",
            "id,order_id,vendor_id,product_name,variant_name",
            "order_id",
            order_ids,
        )
    )
    profile_by_id = {str(row["id"]): row for row in profiles}
    vendor_by_id = {str(row["id"]): row for row in vendors}
    product_by_id = {str(row["id"]): row for row in products}
    variant_by_id = {str(row["id"]): row for row in variants}
    order_by_id = {str(row["id"]): row for row in orders}
    item_by_id = {str(row["id"]): row for row in order_items}
    shipment_by_id = {str(row["id"]): row for row in shipments}

    inferred_vendor_ids = set(vendor_ids)
    for product in products:
        if product.get("vendor_id"):
            inferred_vendor_ids.add(str(product["vendor_id"]))
    for item in order_items:
        if item.get("vendor_id"):
            inferred_vendor_ids.add(str(item["vendor_id"]))
    for shipment in shipments:
        if shipment.get("vendor_id"):
            inferred_vendor_ids.add(str(shipment["vendor_id"]))
    extra_vendors = _fetch_by_ids(
        "vendors",
        "id,business_name,legal_name",
        "id",
        inferred_vendor_ids - set(vendor_by_id),
    )
    vendor_by_id.update({
        str(row["id"]): row for row in extra_vendors
    })

    enriched = []
    for row in records:
        actor_id = str(row.get("actor_id") or row.get("changed_by") or "")
        profile = profile_by_id.get(actor_id, {})
        actor_role = row.get("actor_role") or profile.get("role")
        actor_type = row.get("actor_type")
        if not actor_type:
            actor_type = (
                "admin"
                if profile.get("role") == "admin"
                else "vendor"
                if actor_role == "owner"
                else "vendor_staff"
                if profile.get("role") == "vendor"
                else "unknown"
            )

        entity_type = row.get("entity_type") or (
            "order_item" if row.get("order_item_id") else "order"
        )
        entity_id = str(
            row.get("entity_id")
            or row.get("order_item_id")
            or row.get("order_id")
            or ""
        )
        order_item = item_by_id.get(str(row.get("order_item_id") or ""))
        shipment = shipment_by_id.get(entity_id)
        product = product_by_id.get(entity_id)
        variant = variant_by_id.get(entity_id)
        if variant:
            product = product_by_id.get(str(variant.get("product_id") or ""))
        if order_item:
            product_name = order_item.get("product_name") or "Order item"
            variant_name = order_item.get("variant_name")
            entity_name = (
                f"{product_name} · {variant_name}"
                if variant_name
                else product_name
            )
        elif product:
            entity_name = product.get("name") or "Product"
        elif variant:
            entity_name = variant.get("name") or (
                product.get("name") if product else "Product variant"
            )
        elif entity_type == "order":
            order = order_by_id.get(entity_id, {})
            entity_name = order.get("order_number") or "Order"
        elif shipment:
            entity_name = "Shipment"
        else:
            entity_name = (
                row.get("metadata", {}).get("entity_name")
                or entity_type
                or "Activity"
            )

        linked_order_id = str(
            row.get("order_id")
            or (order_item or {}).get("order_id")
            or (shipment or {}).get("order_id")
            or (entity_id if entity_type == "order" else "")
        )
        order_number = (
            order_by_id.get(linked_order_id, {}).get("order_number")
            if linked_order_id
            else None
        )
        linked_vendor_id = str(
            row.get("vendor_id")
            or (product or {}).get("vendor_id")
            or (order_item or {}).get("vendor_id")
            or (shipment or {}).get("vendor_id")
            or ""
        )
        event_vendor_ids = (
            {linked_vendor_id}
            if linked_vendor_id
            else {
                str(item["vendor_id"])
                for item in order_items
                if (
                    linked_order_id
                    and str(item.get("order_id")) == linked_order_id
                    and item.get("vendor_id")
                )
            }
        )
        event_vendors = [
            {
                "id": vendor_id,
                "name": (
                    vendor_by_id.get(vendor_id, {}).get("business_name")
                    or vendor_by_id.get(vendor_id, {}).get("legal_name")
                    or None
                ),
            }
            for vendor_id in sorted(event_vendor_ids)
        ]
        vendor = vendor_by_id.get(linked_vendor_id, {})

        activity_type = row.get("activity_type") or (
            "order_item_status_changed"
            if row.get("order_item_id")
            else "order_status_changed"
        )
        previous_status = row.get("previous_status")
        status = row.get("status")
        enriched.append({
            "id": str(row.get("id") or ""),
            "activity_type": activity_type,
            "entity_type": entity_type,
            "entity_id": entity_id or None,
            "entity_name": entity_name,
            "order_number": order_number,
            "old_value": row.get("old_value") or (
                {"status": previous_status} if previous_status else None
            ),
            "new_value": row.get("new_value") or (
                {"status": status} if status else None
            ),
            "notes": row.get("notes"),
            "actor": {
                "id": actor_id or None,
                "name": profile.get("full_name") or "Unknown user",
                "type": actor_type,
                "role": actor_role or actor_type,
            },
            "vendor": {
                "id": linked_vendor_id or None,
                "name": (
                    vendor.get("business_name")
                    or vendor.get("legal_name")
                    or None
                ),
            },
            "vendors": event_vendors,
            "created_at": row.get("created_at"),
        })
    return enriched


def get_order_status_history(
    order_id: str,
    vendor_id: str | None = None,
) -> list[dict[str, Any]]:
    try:
        query = (
            supabase_admin.table("order_status_history")
            .select("*")
            .eq("order_id", order_id)
            .order("created_at")
            .limit(200)
        )
        rows = query.execute().data or []
    except Exception as exc:
        logger.exception("Unable to load order status history")
        raise HTTPException(
            status_code=503,
            detail="Unable to load order status history.",
        ) from exc

    if vendor_id:
        rows = [
            row for row in rows
            if not row.get("vendor_id")
            or str(row.get("vendor_id")) == str(vendor_id)
        ]

    enriched = enrich_activity_rows(rows)
    if vendor_id:
        for row in enriched:
            row["vendors"] = [
                vendor
                for vendor in row.get("vendors", [])
                if str(vendor.get("id")) == str(vendor_id)
            ]
            row["vendor"] = (
                row["vendors"][0]
                if row["vendors"]
                else {"id": None, "name": None}
            )
    return enriched


def get_activity_feed(
    *,
    limit: int,
    offset: int,
    vendor_id: str | None = None,
    permissions: set[str] | None = None,
) -> dict[str, Any]:
    allowed_types = (
        set().union(*(
            activity_types
            for permission, activity_types
            in VENDOR_ACTIVITY_PERMISSIONS.items()
            if permissions and permission in permissions
        ))
        if vendor_id
        else None
    )
    if vendor_id and not allowed_types:
        raise HTTPException(
            status_code=403,
            detail="You do not have permission to view activity.",
        )

    fetch_limit = limit + offset
    activities = []
    history = []
    activity_total = 0
    history_total = 0

    try:
        if not vendor_id or allowed_types:
            activity_query = (
                supabase_admin.table("audit_activities")
                .select("*", count="exact")
                .order("created_at", desc=True)
                .limit(fetch_limit)
            )
            if vendor_id:
                activity_query = (
                    activity_query
                    .eq("vendor_id", vendor_id)
                    .in_("activity_type", sorted(allowed_types))
                )
            activity_result = activity_query.execute()
            activities = activity_result.data or []
            activity_total = activity_result.count or 0

        history_permissions = permissions or set()
        if (
            not vendor_id
            or "orders.view" in history_permissions
            or "shipping.view" in history_permissions
        ):
            history_query = (
                supabase_admin.table("order_status_history")
                .select("*", count="exact")
                .order("created_at", desc=True)
                .limit(fetch_limit)
            )
            if vendor_id:
                history_query = history_query.eq("vendor_id", vendor_id)
                if "orders.view" not in history_permissions:
                    history_query = history_query.in_(
                        "status",
                        ["shipped", "delivered"],
                    )
            history_result = history_query.execute()
            history = history_result.data or []
            history_total = history_result.count or 0
    except Exception as exc:
        logger.exception("Unable to load activity feed")
        raise HTTPException(
            status_code=503,
            detail="Unable to load activity.",
        ) from exc

    combined = activities + history
    combined.sort(
        key=lambda row: str(row.get("created_at") or ""),
        reverse=True,
    )
    page = combined[offset:offset + limit]
    return {
        "items": enrich_activity_rows(page),
        "total": activity_total + history_total,
        "limit": limit,
        "offset": offset,
    }
