import logging
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin
from app.core.supabase import supabase
from app.services.activity_service import record_admin_activity
from app.schemas.admin.products import (
    AdminProductCreate,
    AdminProductUpdate,
)


logger = logging.getLogger(__name__)

ProductStatus = Literal[
    "draft", "pending", "active", "rejected", "archived"
]

ApprovalStatus = Literal[
    "pending", "approved", "rejected"
]


def _database_error(exc: Exception) -> HTTPException:
    logger.error("Product database operation failed: %r", exc)

    message = str(exc).lower()

    if "product_not_found" in message:
        return HTTPException(404, "Product not found")

    if "duplicate key" in message or "unique constraint" in message:
        return HTTPException(
            409,
            "A product slug or variant SKU already exists",
        )

    if (
        "foreign key" in message
        or "invalid input syntax for type uuid" in message
    ):
        return HTTPException(
            400,
            "Invalid product, vendor, or category ID",
        )

    if "compare-at price" in message or "primary image" in message:
        return HTTPException(
            422,
            "The compare-at price or primary image is invalid.",
        )

    return HTTPException(500, "Product operation failed")


# ---------------------------------------------------------
# LIST PRODUCTS
# ---------------------------------------------------------

def list_products(
    status_filter: ProductStatus | None = Query(
        default=None,
        alias="status",
    ),
    approval_status: ApprovalStatus | None = Query(
        default=None,
        alias="approval_status",
    ),
    search: str | None = None,
    category_id: UUID | None = None,
    vendor_id: UUID | None = None,
    featured: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    try:
        query = supabase.table("products").select(
            "*, "
            "categories(name), "
            "product_images(image_url, is_primary, sort_order), "
            "product_variants(price, stock_quantity, is_active)",
            count="exact",
        )

        # Existing operational status filter
        if status_filter:
            query = query.eq("status", status_filter)

        # New approval status filter
        if approval_status == "pending":
            query = query.or_(
                "approval_status.eq.pending,approval_status.is.null"
            )
        elif approval_status:
            query = query.eq("approval_status", approval_status)

        if category_id:
            query = query.eq("category_id", str(category_id))

        if vendor_id:
            query = query.eq("vendor_id", str(vendor_id))

        if featured is not None:
            query = query.eq("is_featured", featured)

        if search and search.strip():
            query = query.ilike(
                "name",
                f"%{search.strip()}%",
            )

        result = (
            query.order("created_at", desc=True)
            .range(offset, offset + limit - 1)
            .execute()
        )

        products = result.data or []

        # Load vendor information in one batch so the Admin Products
        # page can display the vendor without making one API request
        # per product.
        vendor_ids = list(
            {
                str(product.get("vendor_id"))
                for product in products
                if product.get("vendor_id")
            }
        )

        vendors_by_id = {}

        if vendor_ids:
            vendors_result = (
                supabase.table("vendors")
                .select(
                    "id, business_name, legal_name, slug, logo_url"
                )
                .in_("id", vendor_ids)
                .execute()
            )

            vendors_by_id = {
                str(vendor.get("id")): vendor
                for vendor in (vendors_result.data or [])
                if vendor.get("id")
            }

        items = []

        for product in products:
            item = dict(product)

            images = item.get("product_images") or []
            variants = item.get("product_variants") or []
            category = item.get("categories")

            vendor = vendors_by_id.get(
                str(item.get("vendor_id"))
            )

            if isinstance(category, list):
                category = category[0] if category else None

            primary_image = next(
                (
                    image
                    for image in images
                    if image.get("is_primary")
                    and image.get("image_url")
                ),
                None,
            )

            if primary_image is None:
                available_images = [
                    image
                    for image in images
                    if image.get("image_url")
                ]

                primary_image = min(
                    available_images,
                    key=lambda image: int(
                        image.get("sort_order") or 0
                    ),
                    default=None,
                )

            variant = next(
                (
                    entry
                    for entry in variants
                    if entry.get("is_active") is not False
                ),
                variants[0] if variants else None,
            )

            item["primary_image_url"] = (
                primary_image.get("image_url")
                if primary_image
                else None
            )

            item["category_name"] = (
                category.get("name")
                if isinstance(category, dict)
                else None
            )

            item["price"] = (
                variant.get("price")
                if variant
                else None
            )

            item["stock_quantity"] = (
                variant.get("stock_quantity")
                if variant
                else None
            )

            # Vendor information is exposed for the Admin Products
            # page and for notification-driven product navigation.
            item["vendor_name"] = (
                vendor.get("business_name")
                if isinstance(vendor, dict)
                else None
            )
            item["vendor_business_name"] = (
                vendor.get("business_name")
                if isinstance(vendor, dict)
                else None
            )
            item["vendor"] = vendor

            # Always expose approval status
            item["approval_status"] = (
                item.get("approval_status")
                or "pending"
            )

            items.append(item)

        return {
            "items": items,
            "total": result.count or 0,
            "limit": limit,
            "offset": offset,
        }

    except Exception as exc:
        raise HTTPException(
            500,
            "Unable to retrieve products",
        ) from exc


# ---------------------------------------------------------
# GET PRODUCT
# ---------------------------------------------------------

def get_product(product_id: UUID):
    try:
        result = (
            supabase.table("products")
            .select(
                "*, product_images(*), product_variants(*)"
            )
            .eq("id", str(product_id))
            .maybe_single()
            .execute()
        )

        if not result.data:
            raise HTTPException(
                404,
                "Product not found",
            )

        product = dict(result.data)

        # Include the vendor details so the full Admin Product Details
        # view can show which vendor submitted the product.
        vendor_id = product.get("vendor_id")

        if vendor_id:
            vendor_result = (
                supabase.table("vendors")
                .select(
                    "id, business_name, legal_name, slug, logo_url"
                )
                .eq("id", str(vendor_id))
                .maybe_single()
                .execute()
            )

            product["vendor"] = vendor_result.data
            product["vendor_name"] = (
                vendor_result.data.get("business_name")
                if vendor_result.data
                else None
            )
            product["vendor_business_name"] = (
                vendor_result.data.get("business_name")
                if vendor_result.data
                else None
            )
        else:
            product["vendor"] = None
            product["vendor_name"] = None
            product["vendor_business_name"] = None

        product["approval_status"] = (
            product.get("approval_status")
            or "pending"
        )

        return product

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            500,
            "Unable to retrieve product",
        ) from exc


# ---------------------------------------------------------
# CREATE PRODUCT
# KEEP EXISTING ADMIN CREATION FLOW
# ---------------------------------------------------------

def create_product(payload: AdminProductCreate):
    try:
        result = supabase.rpc(
            "admin_create_product",
            {
                "p_product": payload.model_dump(
                    exclude={"variants", "images"},
                    mode="json",
                ),
                "p_variants": [
                    item.model_dump(mode="json")
                    for item in payload.variants
                ],
                "p_images": [
                    item.model_dump(mode="json")
                    for item in payload.images
                ],
            },
        ).execute()

        if not result.data:
            raise HTTPException(
                500,
                "Product creation returned no result",
            )

        return {
            "message": "Product created successfully",
            **result.data,
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise _database_error(exc) from exc


# ---------------------------------------------------------
# UPDATE PRODUCT
# EXISTING ADMIN UPDATE FLOW
# ---------------------------------------------------------

def update_product(
    product_id: UUID,
    payload: AdminProductUpdate,
):
    try:
        changes = payload.model_dump(
            exclude_unset=True,
            exclude={"variants", "images"},
            mode="json",
        )

        for field in (
            "category_id",
            "name",
            "slug",
            "status",
            "is_featured",
        ):
            if field in changes and changes[field] is None:
                raise HTTPException(
                    422,
                    f"{field} cannot be null",
                )

        variants_payload = (
            [
                item.model_dump(mode="json")
                for item in payload.variants
            ]
            if "variants" in payload.model_fields_set
            else None
        )

        images_payload = (
            [
                item.model_dump(mode="json")
                for item in payload.images
            ]
            if "images" in payload.model_fields_set
            else None
        )

        result = supabase.rpc(
            "admin_update_product",
            {
                "p_product_id": str(product_id),
                "p_changes": changes,
                "p_variants": variants_payload,
                "p_images": images_payload,
            },
        ).execute()

        if not result.data:
            raise HTTPException(
                500,
                "Product update returned no result",
            )

        return {
            "message": "Product updated successfully",
            **result.data,
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise _database_error(exc) from exc


# ---------------------------------------------------------
# EXISTING PRODUCT STATUS UPDATE
# ---------------------------------------------------------

def update_product_status(
    product_id: UUID,
    new_status: ProductStatus,
    current_admin,
):
    try:
        existing = (
            supabase.table("products")
            .select("id,name,status")
            .eq("id", str(product_id))
            .maybe_single()
            .execute()
        )
        if not existing.data:
            raise HTTPException(404, "Product not found")

        result = (
            supabase.table("products")
            .update(
                {
                    "status": new_status,
                    "updated_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                }
            )
            .eq("id", str(product_id))
            .execute()
        )

        if not result.data:
            raise HTTPException(
                404,
                "Product not found",
            )

        record_admin_activity(
            str(current_admin.id),
            activity_type=(
                "product_activated"
                if new_status == "active"
                else "product_deactivated"
                if existing.data.get("status") == "active"
                else "product_status_updated"
            ),
            entity_type="product",
            entity_id=str(product_id),
            old_value={"status": existing.data.get("status")},
            new_value={"status": new_status},
        )

        return {
            "message": "Product status updated",
            "product": result.data[0],
        }

    except HTTPException:
        raise

    except Exception as exc:
        raise HTTPException(
            500,
            "Unable to update product status",
        ) from exc


# ---------------------------------------------------------
# APPROVE / REJECT PRODUCT
# ---------------------------------------------------------

def _get_vendor_notification_recipients(vendor_id: str) -> list[str]:
    try:
        members_result = (
            supabase.table("vendor_members")
            .select("user_id")
            .eq("vendor_id", vendor_id)
            .eq("is_active", True)
            .execute()
        )
    except Exception as exc:
        logger.exception(
            "Unable to load vendor notification recipients for %s",
            vendor_id,
        )
        raise HTTPException(
            503,
            "Unable to prepare a notification for the vendor.",
        ) from exc

    recipient_ids = sorted({
        str(member["user_id"])
        for member in members_result.data or []
        if member.get("user_id")
    })
    if not recipient_ids:
        raise HTTPException(
            409,
            "The vendor has no active members to notify.",
        )

    return recipient_ids


def _notify_vendor_of_product_rejection(
    product_id: str,
    product_name: str,
    reason: str,
    recipient_ids: list[str],
) -> None:
    message = (
        f'Please update "{product_name}" and resubmit it for approval. '
        f"Admin note: {reason}"
    )
    existing_result = (
        supabase.table("notifications")
        .select("id, recipient_id")
        .in_("recipient_id", recipient_ids)
        .eq("recipient_role", "vendor")
        .eq("notification_type", "product_rejected")
        .eq("reference_id", product_id)
        .order("created_at", desc=True)
        .execute()
    )

    latest_by_recipient = {}
    for notification in existing_result.data or []:
        recipient_id = str(notification.get("recipient_id") or "")
        notification_id = notification.get("id")
        if recipient_id and notification_id:
            latest_by_recipient.setdefault(
                recipient_id,
                str(notification_id),
            )

    for notification_id in latest_by_recipient.values():
        (
            supabase.table("notifications")
            .update({
                "title": "Product changes requested",
                "message": message,
                "is_read": False,
                "created_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            })
            .eq("id", notification_id)
            .execute()
        )

    missing_recipients = [
        recipient_id
        for recipient_id in recipient_ids
        if recipient_id not in latest_by_recipient
    ]
    if missing_recipients:
        supabase.table("notifications").insert([
            {
                "recipient_id": recipient_id,
                "recipient_role": "vendor",
                "title": "Product changes requested",
                "message": message,
                "notification_type": "product_rejected",
                "reference_type": "product",
                "reference_id": product_id,
                "is_read": False,
            }
            for recipient_id in missing_recipients
        ]).execute()


def update_product_approval(
    product_id: UUID,
    approval_status: ApprovalStatus,
    rejection_reason: str | None = Query(
        default=None,
        max_length=1000,
    ),
    current_admin=None,
):
    try:
        product_result = (
            supabase.table("products")
            .select(
                "id, name, description, approval_status, status, vendor_id"
            )
            .eq("id", str(product_id))
            .maybe_single()
            .execute()
        )

        if not product_result.data:
            raise HTTPException(
                404,
                "Product not found",
            )

        if (
            approval_status == "approved"
            and not str(
                product_result.data.get("description") or ""
            ).strip()
        ):
            raise HTTPException(
                422,
                "Product description is required.",
            )

        normalized_rejection_reason = (
            rejection_reason.strip()
            if rejection_reason is not None
            else ""
        )
        if (
            approval_status == "rejected"
            and rejection_reason is not None
            and not normalized_rejection_reason
        ):
            raise HTTPException(
                422,
                "Enter a reason to send to the vendor.",
            )

        notification_recipients = []
        if approval_status == "rejected" and normalized_rejection_reason:
            vendor_id = product_result.data.get("vendor_id")
            if not vendor_id:
                raise HTTPException(
                    409,
                    "This product has no vendor to notify.",
                )
            notification_recipients = (
                _get_vendor_notification_recipients(str(vendor_id))
            )

        update_data = {
            "approval_status": approval_status,
            "updated_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        # Approved products become active
        if approval_status == "approved":
            update_data["status"] = "active"

        # Rejected products must not remain active
        elif approval_status == "rejected":
            update_data["status"] = "rejected"

        result = (
            supabase.table("products")
            .update(update_data)
            .eq("id", str(product_id))
            .execute()
        )

        if not result.data:
            raise HTTPException(
                404,
                "Product not found",
            )

        record_admin_activity(
            str(current_admin.id),
            activity_type=(
                "product_activated"
                if approval_status == "approved"
                else "product_deactivated"
            ),
            entity_type="product",
            entity_id=str(product_id),
            old_value={
                "approval_status": product_result.data.get("approval_status"),
                "status": product_result.data.get("status"),
            },
            new_value={
                "approval_status": approval_status,
                "status": result.data[0].get("status"),
            },
        )

        if notification_recipients:
            try:
                _notify_vendor_of_product_rejection(
                    product_id=str(product_id),
                    product_name=str(
                        product_result.data.get("name")
                        or "your product"
                    ),
                    reason=normalized_rejection_reason,
                    recipient_ids=notification_recipients,
                )
            except Exception as exc:
                logger.exception(
                    "Product %s was rejected but its vendor could not be notified",
                    product_id,
                )
                raise HTTPException(
                    503,
                    "Product was rejected, but the vendor could not be notified.",
                ) from exc

        return {
            "message": (
                "Product approved successfully"
                if approval_status == "approved"
                else "Product rejected successfully"
            ),
            "product": result.data[0],
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Unable to update product approval for product %s",
            product_id,
        )
        raise HTTPException(
            500,
            "Unable to update product approval",
        ) from exc


def review_product_deletion_request(
    product_id: UUID,
    request_id: UUID,
    approval_status: Literal["approved", "rejected"],
    current_admin=Depends(get_current_admin),
):
    try:
        admin_id = current_admin.id

        result = supabase.rpc(
            "admin_review_product_deletion_request",
            {
                "p_product_id": str(product_id),
                "p_request_id": str(request_id),
                "p_approval_status": approval_status,
                "p_reviewed_by": str(admin_id),
            },
        ).execute()

        if not result.data:
            raise HTTPException(
                500,
                "Product deletion review returned no result",
            )

        return result.data

    except HTTPException:
        raise

    except Exception as exc:
        message = str(exc).lower()
        logger.error("Product deletion review failed: %r", exc)

        if "deletion_request_not_found" in message:
            raise HTTPException(
                404,
                "Pending product deletion request not found",
            ) from exc

        if "deletion_request_not_pending" in message:
            raise HTTPException(
                409,
                "Product deletion request has already been reviewed",
            ) from exc

        raise HTTPException(
            500,
            "Unable to review product deletion request",
        ) from exc


# ---------------------------------------------------------
# ARCHIVE PRODUCT
# ---------------------------------------------------------

def archive_product(product_id: UUID, current_admin):
    try:
        existing = (
            supabase.table("products")
            .select("id,status")
            .eq("id", str(product_id))
            .maybe_single()
            .execute()
        )
        if not existing.data:
            raise HTTPException(404, "Product not found")

        existing_status = str(
            existing.data.get("status") or ""
        ).strip().lower()
        if existing_status == "deleted":
            raise HTTPException(
                409,
                "Deleted products cannot be archived.",
            )
        if existing_status == "archived":
            return {
                "message": "Product is already archived.",
                "product": existing.data,
            }

        result = (
            supabase.table("products")
            .update(
                {
                    "status": "archived",
                    "updated_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                }
            )
            .eq("id", str(product_id))
            .execute()
        )

        if not result.data:
            raise HTTPException(
                404,
                "Product not found",
            )

        record_admin_activity(
            str(current_admin.id),
            activity_type="product_deactivated",
            entity_type="product",
            entity_id=str(product_id),
            old_value={"status": existing.data.get("status")},
            new_value={"status": "archived"},
        )

        return {
            "message": "Product archived successfully",
            "product": result.data[0],
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Unable to archive product %s",
            product_id,
        )
        raise HTTPException(
            500,
            "Unable to archive product",
        ) from exc