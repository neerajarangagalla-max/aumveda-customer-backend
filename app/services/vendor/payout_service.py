
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from uuid import UUID
import logging

from fastapi import HTTPException, status

from app.core.supabase import supabase_admin


logger = logging.getLogger(__name__)
LOOKUP_BATCH_SIZE = 100


PAYOUT_STATUSES = {
    "pending",
    "processing",
    "paid",
    "failed",
    "unpaid",
}


# ============================================================
# INTERNAL HELPERS
# ============================================================

def _validate_uuid(value: str, field: str) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field}.",
        )


def _money(value) -> Decimal:
    try:
        amount = Decimal(str(value if value is not None else 0))

        if not amount.is_finite():
            raise ValueError("Invalid monetary amount")

        return amount.quantize(Decimal("0.01"))

    except (InvalidOperation, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Invalid financial amount in payout records.",
        )


def _amount(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


def _safe_payout(row: dict) -> dict:
    """
    Return vendor-facing payout fields only.

    Do not expose:
      - platform commission revenue
      - other vendors' payouts
      - internal administration notes
      - platform gross-sales calculations
    """
    payout_id = str(row.get("id") or "")

    return {
        "id": row.get("id"),
        "payout_id": f"PAY-{payout_id[:8].upper()}" if payout_id else None,
        "record_type": "transfer",
        "vendor_id": row.get("vendor_id"),
        "amount": _amount(_money(row.get("amount"))),
        "status": row.get("status"),
        "transfer_status": str(row.get("status") or "").strip().lower() or None,
        "payment_reference": row.get("payment_reference"),
        "processed_at": row.get("processed_at"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
    }


def _safe_bill_payout(row: dict) -> dict:
    """
    Return vendor-facing bill payout fields only.

    Never selects or exposes admin_commission.
    """
    bill_id = str(row.get("id") or "")
    bill_status = str(row.get("status") or "").strip().lower()
    normalized_status = "paid" if bill_status == "paid" else "unpaid"

    return {
        "id": f"bill-{bill_id}",
        "bill_id": bill_id,
        "payout_id": f"BILL-{bill_id[:8].upper()}" if bill_id else None,
        "record_type": "bill",
        "vendor_id": row.get("vendor_id"),
        "amount": _amount(_money(row.get("vendor_payable"))),
        "gross_sales": _amount(_money(row.get("gross_sales"))),
        "return_adjustments": _amount(
            _money(row.get("return_adjustments"))
        ),
        "order_count": int(row.get("order_count") or 0),
        "period_start": row.get("period_start"),
        "period_end": row.get("period_end"),
        "status": normalized_status,
        "transfer_status": normalized_status,
        "payment_reference": f"BILL-{bill_id[:8].upper()}",
        "processed_at": row.get("paid_at"),
        "created_at": row.get("sent_at") or row.get("created_at"),
        "bill_created_at": row.get("created_at"),
        "updated_at": (
            row.get("paid_at")
            or row.get("sent_at")
            or row.get("created_at")
        ),
    }


def _load_rows_by_ids(
    table_name: str,
    columns: str,
    ids: list[str],
    id_column: str = "id",
) -> dict[str, dict]:
    records: dict[str, dict] = {}
    unique_ids = sorted({str(value) for value in ids if value})
    if not unique_ids:
        return records

    for offset in range(0, len(unique_ids), LOOKUP_BATCH_SIZE):
        batch = unique_ids[offset:offset + LOOKUP_BATCH_SIZE]
        response = (
            supabase_admin
            .table(table_name)
            .select(columns)
            .in_(id_column, batch)
            .execute()
        )
        for row in response.data or []:
            row_id = row.get(id_column)
            if row_id:
                records[str(row_id)] = row

    return records


def _load_vendor_name(vendor_id: str) -> str:
    response = (
        supabase_admin
        .table("vendors")
        .select("id,business_name,legal_name")
        .eq("id", vendor_id)
        .limit(1)
        .execute()
    )
    rows = response.data or []
    if not rows:
        return "Vendor"
    vendor = rows[0]
    return (
        vendor.get("business_name")
        or vendor.get("legal_name")
        or "Vendor"
    )


def _build_vendor_bill_detail(vendor_id: str, bill_row: dict) -> dict:
    """
    Build vendor-safe line-item breakdown for a sent vendor bill.

    Never selects or returns admin_commission.
    """
    base = _safe_bill_payout(bill_row)
    bill_id = str(bill_row.get("id") or "")
    bill_status = base["status"]
    vendor_name = _load_vendor_name(vendor_id)

    lines_response = (
        supabase_admin
        .table("vendor_bill_lines")
        .select(
            "id,"
            "bill_id,"
            "source_type,"
            "source_id,"
            "order_item_id,"
            "payable_amount,"
            "gross_sales,"
            "created_at"
        )
        .eq("bill_id", bill_id)
        .order("created_at")
        .execute()
    )
    bill_lines = lines_response.data or []

    order_item_ids = [
        str(line.get("order_item_id") or "")
        for line in bill_lines
        if line.get("order_item_id")
    ]
    return_ids = [
        str(line.get("source_id") or "")
        for line in bill_lines
        if str(line.get("source_type") or "") in {"return", "exchange"}
        and line.get("source_id")
    ]

    order_items_by_id = _load_rows_by_ids(
        "order_items",
        "id,order_id,product_name,quantity,unit_price,total_price,created_at",
        order_item_ids,
    )
    orders_by_id = _load_rows_by_ids(
        "orders",
        "id,order_number,created_at",
        [
            str(item.get("order_id") or "")
            for item in order_items_by_id.values()
            if item.get("order_id")
        ],
    )
    returns_by_id = _load_rows_by_ids(
        "return_requests",
        "id,request_type,requested_quantity,created_at",
        return_ids,
    )

    detail_items = []
    for line in bill_lines:
        source_type = str(line.get("source_type") or "sale").lower()
        source_id = str(line.get("source_id") or "")
        order_item_id = str(line.get("order_item_id") or "")
        order_item = order_items_by_id.get(order_item_id, {})
        order_id = str(order_item.get("order_id") or "")
        order = orders_by_id.get(order_id, {})

        line_payable = _money(line.get("payable_amount"))
        line_gross_sales = _money(line.get("gross_sales"))
        line_adjustment = (
            -line_payable
            if source_type == "return"
            else Decimal("0.00")
        )

        orig_qty = int(order_item.get("quantity") or 0)
        orig_total = _money(order_item.get("total_price"))
        unit_price = _money(order_item.get("unit_price"))

        if source_type in {"return", "exchange"}:
            return_req = returns_by_id.get(source_id, {})
            qty = int(return_req.get("requested_quantity") or orig_qty or 1)
            if orig_qty > 0:
                item_total = (
                    orig_total * Decimal(qty) / Decimal(orig_qty)
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            else:
                item_total = orig_total
            item_created_at = (
                return_req.get("created_at")
                or line.get("created_at")
                or order_item.get("created_at")
            )
        else:
            qty = orig_qty
            item_total = orig_total
            item_created_at = (
                order_item.get("created_at")
                or line.get("created_at")
            )

        detail_items.append({
            "id": str(line.get("id") or f"{source_type}:{source_id}"),
            "entry_type": source_type,
            "order_id": order_id or None,
            "order_number": order.get("order_number"),
            "product_name": order_item.get("product_name"),
            "quantity": qty,
            "unit_price": _amount(unit_price),
            "total_price": _amount(item_total),
            "gross_sales": _amount(line_gross_sales),
            "adjustment_amount": _amount(line_adjustment),
            "vendor_payable": _amount(line_payable),
            "payout_status": bill_status,
            "created_at": item_created_at,
        })

    payable = _money(bill_row.get("vendor_payable"))
    paid = payable if bill_status == "paid" else Decimal("0.00")
    unpaid = payable if bill_status == "unpaid" else Decimal("0.00")

    return {
        **base,
        "vendor_name": vendor_name,
        "items": detail_items,
        "totals": {
            "vendor_payable": _amount(payable),
            "paid": _amount(paid),
            "unpaid": _amount(unpaid),
            "currency": "INR",
        },
    }


def _build_vendor_transfer_detail(vendor_id: str, payout_row: dict) -> dict:
    """
    Build vendor-safe line-item breakdown for a payout transfer.

    Never selects or returns admin_commission.
    """
    base = _safe_payout(payout_row)
    payout_id = str(payout_row.get("id") or "")
    payout_status = str(payout_row.get("status") or "").strip().lower()
    is_paid = payout_status == "paid"
    vendor_name = _load_vendor_name(vendor_id)

    alloc_response = (
        supabase_admin
        .table("vendor_payout_allocations")
        .select("id,payout_id,order_item_id,amount,created_at")
        .eq("payout_id", payout_id)
        .order("created_at")
        .execute()
    )
    allocations = alloc_response.data or []

    order_items_by_id = _load_rows_by_ids(
        "order_items",
        "id,order_id,product_name,quantity,unit_price,total_price,created_at",
        [
            str(alloc.get("order_item_id") or "")
            for alloc in allocations
            if alloc.get("order_item_id")
        ],
    )
    orders_by_id = _load_rows_by_ids(
        "orders",
        "id,order_number,created_at",
        [
            str(item.get("order_id") or "")
            for item in order_items_by_id.values()
            if item.get("order_id")
        ],
    )

    detail_items = []
    for alloc in allocations:
        order_item_id = str(alloc.get("order_item_id") or "")
        order_item = order_items_by_id.get(order_item_id, {})
        order_id = str(order_item.get("order_id") or "")
        order = orders_by_id.get(order_id, {})
        alloc_amount = _money(alloc.get("amount"))

        detail_items.append({
            "id": str(alloc.get("id") or order_item_id),
            "entry_type": "sale",
            "order_id": order_id or None,
            "order_number": order.get("order_number"),
            "product_name": order_item.get("product_name"),
            "quantity": int(order_item.get("quantity") or 0),
            "unit_price": _amount(_money(order_item.get("unit_price"))),
            "total_price": _amount(_money(order_item.get("total_price"))),
            "vendor_payable": _amount(alloc_amount),
            "payout_status": "paid" if is_paid else "unpaid",
            "created_at": order_item.get("created_at") or alloc.get("created_at"),
        })

    payable = _money(payout_row.get("amount"))
    paid = payable if is_paid else Decimal("0.00")
    unpaid = payable if not is_paid else Decimal("0.00")

    return {
        **base,
        "vendor_name": vendor_name,
        "items": detail_items,
        "totals": {
            "vendor_payable": _amount(payable),
            "paid": _amount(paid),
            "unpaid": _amount(unpaid),
            "currency": "INR",
        },
    }


# ============================================================
# PAYOUT LIST
# ============================================================

def list_vendor_payouts(
    vendor_id: str,
) -> list[dict]:

    vendor_id = _validate_uuid(
        vendor_id,
        "vendor ID",
    )

    try:
        response = (
            supabase_admin
            .table("vendor_payouts")
            .select(
                "id,"
                "vendor_id,"
                "amount,"
                "status,"
                "payment_reference,"
                "processed_at,"
                "created_at,"
                "updated_at"
            )
            .eq("vendor_id", vendor_id)
            .order(
                "created_at",
                desc=True,
            )
            .execute()
        )

        bills_response = (
            supabase_admin
            .table("vendor_bills")
            .select(
                "id,"
                "vendor_id,"
                "period_start,"
                "period_end,"
                "gross_sales,"
                "return_adjustments,"
                "vendor_payable,"
                "order_count,"
                "status,"
                "sent_to_vendor,"
                "sent_at,"
                "created_at,"
                "paid_at"
            )
            .eq("vendor_id", vendor_id)
            .eq("sent_to_vendor", True)
            .order(
                "created_at",
                desc=True,
            )
            .execute()
        )

        items = [
            _safe_payout(row)
            for row in (response.data or [])
        ] + [
            _safe_bill_payout(row)
            for row in (bills_response.data or [])
        ]

        items.sort(
            key=lambda item: str(item.get("created_at") or ""),
            reverse=True,
        )

        return items

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Unable to load vendor payouts"
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load vendor payouts.",
        ) from exc


# ============================================================
# PAYOUT DETAIL
# ============================================================

def get_vendor_payout(
    vendor_id: str,
    payout_id: str,
) -> dict:

    vendor_id = _validate_uuid(
        vendor_id,
        "vendor ID",
    )

    raw_payout_id = str(payout_id or "").strip()
    if raw_payout_id.startswith("bill-"):
        bill_id = _validate_uuid(
            raw_payout_id[5:],
            "payout ID",
        )
        try:
            response = (
                supabase_admin
                .table("vendor_bills")
                .select(
                    "id,"
                    "vendor_id,"
                    "period_start,"
                    "period_end,"
                    "gross_sales,"
                    "return_adjustments,"
                    "vendor_payable,"
                    "order_count,"
                    "status,"
                    "sent_to_vendor,"
                    "sent_at,"
                    "created_at,"
                    "paid_at"
                )
                .eq("id", bill_id)
                .eq("vendor_id", vendor_id)
                .eq("sent_to_vendor", True)
                .limit(1)
                .execute()
            )
            rows = response.data or []
            if not rows:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Payout was not found.",
                )
            return _build_vendor_bill_detail(vendor_id, rows[0])
        except HTTPException:
            raise
        except Exception as exc:
            logger.exception(
                "Unable to load vendor bill payout details"
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to load payout details.",
            ) from exc

    payout_id = _validate_uuid(
        raw_payout_id,
        "payout ID",
    )

    try:
        response = (
            supabase_admin
            .table("vendor_payouts")
            .select(
                "id,"
                "vendor_id,"
                "amount,"
                "status,"
                "payment_reference,"
                "processed_at,"
                "created_at,"
                "updated_at"
            )
            .eq("id", payout_id)
            .eq("vendor_id", vendor_id)
            .limit(1)
            .execute()
        )

        rows = response.data or []

        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payout was not found.",
            )

        return _build_vendor_transfer_detail(vendor_id, rows[0])

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Unable to load vendor payout details"
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to load payout details.",
        ) from exc


# ============================================================
# PAYOUT SUMMARY
# ============================================================

def get_vendor_payout_summary(
    vendor_id: str,
) -> dict:
    """
    Reports only payout records.

    This is NOT the vendor earnings balance.

    pending_amount:
        Scheduled but not yet processed.

    processing_amount:
        Transfer in progress.

    paid_amount:
        Recorded as transferred by Admin.

    failed_amount:
        Failed payout attempts.
        Excluded from amounts due/paid.
    """

    payouts = list_vendor_payouts(vendor_id)

    amounts = {
        key: Decimal("0.00")
        for key in PAYOUT_STATUSES
    }

    counts = {
        key: 0
        for key in PAYOUT_STATUSES
    }

    for payout in payouts:
        payout_status = str(
            payout.get("status") or ""
        ).strip().lower()

        if payout_status not in PAYOUT_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unknown payout status in financial records.",
            )

        payout_amount = _money(
            payout.get("amount")
        )

        if payout_amount < 0:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Invalid negative payout amount.",
            )

        amounts[payout_status] += payout_amount
        counts[payout_status] += 1

    pending_amount = amounts["pending"]
    processing_amount = amounts["processing"]
    paid_amount = amounts["paid"]
    failed_amount = amounts["failed"]
    unpaid_amount = amounts["unpaid"]

    scheduled_amount = (
        pending_amount + processing_amount + unpaid_amount
    )

    recorded_total = sum(
        amounts.values(),
        Decimal("0.00"),
    )

    return {
        "total_payouts": len(payouts),

        # Amount recorded as transferred by Admin.
        "paid_payouts": counts["paid"],
        "paid_amount": _amount(paid_amount),

        # Unpaid vendor bills sent by Admin.
        "unpaid_payouts": counts["unpaid"],
        "unpaid_amount": _amount(unpaid_amount),

        # Scheduled, not yet transferred.
        "pending_payouts": counts["pending"],
        "pending_amount": _amount(pending_amount),

        # In-progress transfers.
        "processing_payouts": counts["processing"],
        "processing_amount": _amount(processing_amount),

        # Failed transfers, reported separately.
        "failed_payouts": counts["failed"],
        "failed_amount": _amount(failed_amount),

        # Pending + processing + unpaid bills.
        "scheduled_amount": _amount(scheduled_amount),

        # All recorded payout attempts, including failed.
        # Not equivalent to total earnings.
        "total_recorded_amount": _amount(recorded_total),

        # Compatibility with the previous API shape.
        # This is NOT the earnings balance.
        "total_net_amount": _amount(recorded_total),
    }
