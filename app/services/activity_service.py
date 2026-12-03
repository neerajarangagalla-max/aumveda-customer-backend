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
        "vendor_product_action",
    },
    "inventory.view": {
        "inventory_stock_updated",
        "vendor_inventory_action",
    },
    "orders.view": {
        "order_item_status_changed",
        "vendor_order_action",
        "vendor_return_action",
    },
    "shipping.view": {
        "shipment_created",
        "shipment_status_changed",
        "vendor_shipping_action",
    },
    "team.manage": {
        "vendor_team_action",
        "vendor_security_action",
    },
    "business.manage": {
        "vendor_business_action",
    },
    "dashboard.view": {
        "vendor_notification_action",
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
    notify_admins: bool = True,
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
    if actor["actor_role"] == "owner":
        actor_name = vendor_name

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

    vendor_context["_activity_logged_for_request"] = True
    if notify_admins:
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
    vendor_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if (
        not isinstance(status, str)
        or not status.strip()
        or status.strip().lower() in {"none", "null", "unknown"}
    ):
        logger.error(
            "Refusing to record order status without a valid target status"
        )
        raise HTTPException(
            status_code=503,
            detail=(
                "The action may have completed, but its history could "
                "not be recorded because the resulting status was invalid."
            ),
        )

    status = status.strip()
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

    if vendor_context is not None:
        vendor_context["_activity_logged_for_request"] = True

    if notify_admins:
        notification_actor_name = actor_name or "Unknown user"
        if actor_type == "vendor" or (
            actor_role and actor_role.strip().lower() == "owner"
        ):
            notification_actor_name = (
                vendor_name or notification_actor_name
            )
        _notify_admins(
            actor_name=notification_actor_name,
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


def _meaningful_person_name(value: Any) -> str | None:
    if not isinstance(value, str):
        return None

    name = value.strip()
    if not name or name.lower() in {
        "customer",
        "unknown",
        "unknown user",
        "vendor staff",
    }:
        return None
    return name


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
        "orders",
        "id,order_number,customer_id,shipping_address",
        "id",
        order_ids,
    )
    order_by_id = {str(row["id"]): row for row in orders}
    initial_order_ids = {
        str(row.get("entity_id") or row.get("order_id"))
        for row in records
        if (
            not row.get("actor_id")
            and not row.get("changed_by")
            and row.get("entity_type") == "order"
            and str(row.get("status") or "").strip().lower()
            in {"placed", "pending"}
        )
    }
    actor_ids.update(
        str(order_by_id[order_id]["customer_id"])
        for order_id in initial_order_ids
        if (
            order_id in order_by_id
            and order_by_id[order_id].get("customer_id")
        )
    )
    memberships = _fetch_by_ids(
        "vendor_members",
        "vendor_id,user_id,member_role",
        "user_id",
        actor_ids,
    )
    memberships_by_user_id: dict[str, list[dict[str, Any]]] = {}
    for membership in memberships:
        user_id = str(membership.get("user_id") or "")
        memberships_by_user_id.setdefault(user_id, []).append(membership)

    profiles = _fetch_by_ids(
        "profiles", "id,full_name,role", "id", actor_ids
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
    item_by_id = {str(row["id"]): row for row in order_items}
    shipment_by_id = {str(row["id"]): row for row in shipments}

    inferred_vendor_ids = set(vendor_ids)
    inferred_vendor_ids.update(actor_ids)
    inferred_vendor_ids.update(
        str(membership["vendor_id"])
        for membership in memberships
        if membership.get("vendor_id")
    )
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
        stored_actor_id = row.get("actor_id") or row.get("changed_by")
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
        status = row.get("status")
        order = order_by_id.get(entity_id, {}) if entity_type == "order" else {}
        is_customer_order_creation = (
            not stored_actor_id
            and entity_type == "order"
            and str(status or "").strip().lower() in {"placed", "pending"}
        )
        actor_id = str(
            stored_actor_id
            or (
                order.get("customer_id")
                if is_customer_order_creation
                else ""
            )
            or ""
        )
        profile = profile_by_id.get(actor_id, {})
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
        actor_memberships = memberships_by_user_id.get(actor_id, [])
        membership = next(
            (
                candidate
                for candidate in actor_memberships
                if linked_vendor_id
                and str(candidate.get("vendor_id") or "") == linked_vendor_id
            ),
            (
                actor_memberships[0]
                if not linked_vendor_id and len(actor_memberships) == 1
                else {}
            ),
        )
        linked_vendor_id = (
            linked_vendor_id
            or str(membership.get("vendor_id") or "")
            or (actor_id if actor_id in vendor_by_id else "")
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
        member_role = str(
            membership.get("member_role") or ""
        ).strip().lower()
        profile_role = str(profile.get("role") or "").strip().lower()
        stored_actor_role = str(row.get("actor_role") or "").strip()
        if stored_actor_role.lower() in {"unknown", "none", "null"}:
            stored_actor_role = ""
        actor_role = (
            stored_actor_role
            or (
                "customer"
                if is_customer_order_creation
                else member_role or profile_role
            )
        )
        stored_actor_type = str(row.get("actor_type") or "").strip().lower()
        actor_type = (
            stored_actor_type
            if stored_actor_type
            in {"admin", "customer", "vendor", "vendor_staff"}
            else "customer"
            if is_customer_order_creation or actor_role == "customer"
            else "admin"
            if profile_role == "admin" or actor_role == "admin"
            else "vendor"
            if (
                actor_id == linked_vendor_id
                or member_role == "owner"
                or actor_role == "owner"
            )
            else "vendor_staff"
            if (
                bool(membership)
                or profile_role in {"vendor", "vendor_staff"}
                or actor_role in {"staff", "vendor_staff"}
            )
            else "unknown"
        )

        activity_type = row.get("activity_type") or (
            "order_item_status_changed"
            if row.get("order_item_id")
            else "order_status_changed"
        )
        previous_status = row.get("previous_status")
        profile_name = _meaningful_person_name(profile.get("full_name"))
        if actor_type == "vendor" or (
            actor_role and str(actor_role).strip().lower() == "owner"
        ):
            associated_vendor_name = (
                event_vendors[0].get("name")
                if len(event_vendors) == 1
                else None
            )
            actor_name = (
                vendor.get("business_name")
                or vendor.get("legal_name")
                or associated_vendor_name
                or "Unknown business"
            )
        elif actor_type == "customer":
            shipping_address = (
                order.get("shipping_address")
                if isinstance(order.get("shipping_address"), dict)
                else {}
            )
            actor_name = (
                profile_name
                or _meaningful_person_name(
                    shipping_address.get("recipient_name")
                )
                or "Customer"
            )
        else:
            actor_name = profile_name or {
                "admin": "Admin",
                "vendor_staff": "Vendor staff",
                "customer": "Customer",
            }.get(actor_type, "Unknown user")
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
            "previous_status": previous_status,
            "status": status,
            "from_status": previous_status,
            "to_status": status,
            "notes": row.get("notes"),
            "actor": {
                "id": actor_id or None,
                "name": actor_name,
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


def _fill_missing_previous_statuses(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    previous_by_entity: dict[tuple[str, str], str] = {}
    ordered_records = sorted(
        records,
        key=lambda row: str(row.get("created_at") or ""),
    )
    for row in ordered_records:
        order_id = str(row.get("order_id") or "")
        order_item_id = str(row.get("order_item_id") or "")
        key = (order_id, order_item_id)
        previous_status = row.get("previous_status")
        status = row.get("status")

        if not previous_status and key in previous_by_entity:
            row["previous_status"] = previous_by_entity[key]

        if (
            isinstance(status, str)
            and status.strip()
            and status.strip().lower() not in {"none", "null", "unknown"}
        ):
            previous_by_entity[key] = status.strip()
    return records


def get_order_status_history(
    order_id: str,
    vendor_id: str | None = None,
    order_level_only: bool = False,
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

    if order_level_only:
        rows = [row for row in rows if not row.get("order_item_id")]

    rows = _fill_missing_previous_statuses(rows)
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

    history = _fill_missing_previous_statuses(history)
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
