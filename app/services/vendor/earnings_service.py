
import logging

from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_HALF_UP,
)

from uuid import UUID

from fastapi import HTTPException, status

from app.core.supabase import supabase_admin


logger = logging.getLogger(__name__)

CENT = Decimal("0.01")
PAGE_SIZE = 500
LOOKUP_BATCH_SIZE = 100

EXCLUDED_ORDER_STATUSES = {
    "cancelled",
    "returned",
}

EXCLUDED_ITEM_STATUSES = {
    "cancelled",
    "returned",
    "refunded",
}

EXCLUDED_PAYMENT_STATUSES = {
    "failed",
    "refunded",
    "partially_refunded",
}

VALID_PAYOUT_STATUSES = {
    "paid",
    "pending",
    "processing",
    "failed",
}


# ============================================================
# VALIDATION AND MONEY HELPERS
# ============================================================

def _validate_uuid(value):
    try:
        return str(UUID(str(value)))

    except (TypeError, ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid vendor ID.",
        )


def _decimal(value):
    try:
        amount = Decimal(str(value))

        if not amount.is_finite():
            raise ValueError(
                "Non-finite financial amount."
            )

        return amount

    except (
        TypeError,
        ValueError,
        InvalidOperation,
    ):
        raise HTTPException(
            status_code=500,
            detail="Invalid financial amount.",
        )


def _round_money(value):
    return value.quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )


def _money(value):
    return float(
        _round_money(value)
    )


# ============================================================
# PAGINATED DATABASE READ
# ============================================================

def _read_all(query_factory):
    """
    Load all matching records using pagination.

    Avoid silently calculating financial totals
    from only the first Supabase response page.
    """

    records = []
    offset = 0

    while True:
        result = (
            query_factory()
            .range(
                offset,
                offset + PAGE_SIZE - 1,
            )
            .execute()
        )

        batch = result.data or []

        records.extend(batch)

        if len(batch) < PAGE_SIZE:
            break

        offset += PAGE_SIZE

    return records


# ============================================================
# LOAD VENDOR ORDER ITEMS
# ============================================================

def _load_order_items(vendor_id):
    return _read_all(
        lambda: (
            supabase_admin
            .table("order_items")
            .select(
                "id,"
                "order_id,"
                "vendor_id,"
                "product_name,"
                "quantity,"
                "status,"
                "vendor_net_amount,"
                "created_at"
            )
            .eq("vendor_id", vendor_id)
            .order("id")
        )
    )


# ============================================================
# LOAD PARENT ORDERS
# ============================================================

def _load_orders(order_ids):
    orders = {}

    if not order_ids:
        return orders

    for offset in range(
        0,
        len(order_ids),
        LOOKUP_BATCH_SIZE,
    ):
        batch = order_ids[
            offset:offset + LOOKUP_BATCH_SIZE
        ]

        response = (
            supabase_admin
            .table("orders")
            .select(
                "id,"
                "order_number,"
                "status,"
                "payment_status,"
                "currency,"
                "created_at"
            )
            .in_("id", batch)
            .execute()
        )

        for order in response.data or []:
            orders[str(order["id"])] = order

    return orders


# ============================================================
# LOAD VENDOR PAYOUT ALLOCATIONS
# ============================================================

def _load_payout_allocations():
    """
    Load the existing Admin payout allocations.

    Each allocation connects:
        order_item_id -> payout_id -> vendor_payouts

    This is the source used to determine whether
    a vendor sale has actually been paid.
    """

    try:
        return _read_all(
            lambda: (
                supabase_admin
                .table("vendor_payout_allocations")
                .select(
                    "id,"
                    "payout_id,"
                    "order_item_id,"
                    "amount,"
                    "created_at"
                )
                .order("id")
            )
        )

    except Exception as exc:
        logger.exception(
            "Failed to load vendor payout allocations"
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Vendor payout allocation records "
                "are not available."
            ),
        ) from exc


# ============================================================
# LOAD VENDOR PAYOUTS
# ============================================================

def _load_vendor_payouts(vendor_id):
    """
    Load existing Admin-created vendor payouts.

    Vendor payment status is determined from these
    payout records, not from the customer's order payment.
    """

    try:
        return _read_all(
            lambda: (
                supabase_admin
                .table("vendor_payouts")
                .select(
                    "id,"
                    "vendor_id,"
                    "amount,"
                    "status,"
                    "payment_reference,"
                    "processed_at,"
                    "created_at"
                )
                .eq("vendor_id", vendor_id)
                .order("id")
            )
        )

    except Exception as exc:
        logger.exception(
            "Failed to load vendor payouts"
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Vendor payout records "
                "are not available."
            ),
        ) from exc


# ============================================================
# LOAD VENDOR BILLS & SALE LINES
# ============================================================

def _load_vendor_bills(vendor_id):
    """
    Load Admin-created vendor bills without exposing admin_commission.
    """

    try:
        return _read_all(
            lambda: (
                supabase_admin
                .table("vendor_bills")
                .select(
                    "id,"
                    "vendor_id,"
                    "status,"
                    "paid_at,"
                    "created_at"
                )
                .eq("vendor_id", vendor_id)
                .order("id")
            )
        )

    except Exception as exc:
        logger.exception("Failed to load vendor bills")

        raise HTTPException(
            status_code=500,
            detail="Vendor bill records are not available.",
        ) from exc


def _load_vendor_bill_sale_lines(bill_ids):
    """
    Load sale-line order_item_id mappings for the vendor's bills.
    """

    lines = []

    if not bill_ids:
        return lines

    try:
        for offset in range(
            0,
            len(bill_ids),
            LOOKUP_BATCH_SIZE,
        ):
            batch = bill_ids[
                offset:offset + LOOKUP_BATCH_SIZE
            ]

            response = (
                supabase_admin
                .table("vendor_bill_lines")
                .select("bill_id,source_type,order_item_id")
                .in_("bill_id", batch)
                .eq("source_type", "sale")
                .execute()
            )

            lines.extend(response.data or [])

        return lines

    except Exception as exc:
        logger.exception("Failed to load vendor bill lines")

        raise HTTPException(
            status_code=500,
            detail="Vendor bill line records are not available.",
        ) from exc


# ============================================================
# BUILD PAYOUT LOOKUPS
# ============================================================

def _build_payout_lookups(
    allocations,
    payouts,
    bills=None,
    bill_lines=None,
):
    """
    Build fast lookup dictionaries.

    allocation_by_order_item:
        order_item_id -> allocation

    payout_by_id:
        payout_id -> payout

    An order item is considered paid only when:
        1. It has a payout allocation.
        2. The allocation references a valid payout.
        3. The payout status is 'paid'.
    """

    allocation_by_order_item = {}
    payout_by_id = {}

    for payout in payouts:
        payout_id = payout.get("id")

        if not payout_id:
            continue

        payout_id = str(payout_id)

        payout_status = str(
            payout.get("status") or ""
        ).lower()

        if payout_status not in VALID_PAYOUT_STATUSES:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Unknown payout status in "
                    "financial records."
                ),
            )

        payout_by_id[payout_id] = payout

    for allocation in allocations:
        order_item_id = allocation.get(
            "order_item_id"
        )

        if not order_item_id:
            continue

        order_item_id = str(order_item_id)

        # An order item should only be allocated once.
        # If duplicate allocations exist, fail instead
        # of silently choosing one.
        if order_item_id in allocation_by_order_item:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Duplicate payout allocations "
                    "were found for an order item."
                ),
            )

        allocation_by_order_item[
            order_item_id
        ] = allocation

    bill_by_id = {
        str(bill["id"]): bill
        for bill in (bills or [])
        if bill.get("id")
    }
    bill_by_order_item = {}
    for line in bill_lines or []:
        order_item_id = line.get("order_item_id")
        bill_id = line.get("bill_id")
        if not order_item_id or not bill_id:
            continue
        bill = bill_by_id.get(str(bill_id))
        if bill:
            bill_by_order_item[str(order_item_id)] = bill

    return (
        allocation_by_order_item,
        payout_by_id,
        bill_by_order_item,
    )


# ============================================================
# GET PAYOUT INFORMATION FOR ORDER ITEM
# ============================================================

def _get_order_item_payout(
    order_item_id,
    vendor_amount,
    allocation_by_order_item,
    payout_by_id,
    bill_by_order_item=None,
):
    """
    Determine the vendor payout state for one order item.

    Important:
    - Customer payment status is NOT used here.
    - Admin payout allocation + payout status or paid vendor bill is used.
    """

    order_item_key = str(order_item_id)
    allocation = allocation_by_order_item.get(
        order_item_key
    )

    if not allocation:
        bill = (bill_by_order_item or {}).get(order_item_key)
        if bill and str(bill.get("status") or "").strip().lower() == "paid":
            bill_uuid = str(bill.get("id") or "")
            bill_ref = f"BILL-{bill_uuid[:8].upper()}" if bill_uuid else None
            return {
                "payout_status": "paid",
                "payout_id": bill_ref,
                "payment_reference": bill_ref,
                "paid_at": bill.get("paid_at") or bill.get("created_at"),
            }
        return {
            "payout_status": "unpaid",
            "payout_id": None,
            "payment_reference": None,
            "paid_at": None,
        }

    allocated_amount = _round_money(
        _decimal(
            allocation.get("amount"),
        )
    )

    vendor_amount = _round_money(
        vendor_amount
    )

    # Admin payout allocation should represent
    # the complete vendor payable amount for
    # the selected order item.
    if allocated_amount != vendor_amount:
        raise HTTPException(
            status_code=500,
            detail=(
                "A payout allocation does not match "
                "the full vendor payable amount."
            ),
        )

    payout_id = allocation.get(
        "payout_id"
    )

    payout = payout_by_id.get(
        str(payout_id)
    ) if payout_id else None

    if not payout:
        return {
            "payout_status": "unpaid",
            "payout_id": None,
            "payment_reference": None,
            "paid_at": None,
        }

    payout_status = str(
        payout.get("status") or ""
    ).lower()

    if payout_status == "paid":
        payout_uuid = str(
            payout.get("id")
        )

        return {
            "payout_status": "paid",
            "payout_id": (
                f"PAY-{payout_uuid[:8].upper()}"
                if payout_uuid
                else None
            ),
            "payment_reference": (
                payout.get(
                    "payment_reference"
                )
            ),
            "paid_at": (
                payout.get("processed_at")
                or payout.get("created_at")
            ),
        }

    # pending / processing / failed are not
    # considered paid to the vendor.
    return {
        "payout_status": "unpaid",
        "payout_id": None,
        "payment_reference": None,
        "paid_at": None,
    }


# ============================================================
# VENDOR LEDGER CALCULATION
# ============================================================

def _calculate_vendor_ledger(vendor_id):
    """
    Build the vendor-facing ledger.

    Financial source of truth:
        order_items.vendor_net_amount

    Payment source of truth:
        vendor_payout_allocations
        +
        vendor_payouts.status

    The vendor never receives:
        - gross sale
        - admin commission
        - commission rate
        - platform revenue
    """

    vendor_id = _validate_uuid(
        vendor_id
    )

    try:
        items = _load_order_items(
            vendor_id
        )

        if not items:
            return {
                "entries": [],
                "total_amount": Decimal("0.00"),
                "paid_amount": Decimal("0.00"),
                "unpaid_amount": Decimal("0.00"),
                "paid_count": 0,
                "unpaid_count": 0,
                "legacy_count": 0,
            }

        order_ids = list({
            str(item["order_id"])
            for item in items
            if item.get("order_id")
        })

        orders = _load_orders(
            order_ids
        )

        allocations = _load_payout_allocations()

        payouts = _load_vendor_payouts(
            vendor_id
        )

        bills = _load_vendor_bills(
            vendor_id
        )

        bill_lines = _load_vendor_bill_sale_lines([
            str(bill["id"])
            for bill in bills
            if bill.get("id")
        ])

        (
            allocation_by_order_item,
            payout_by_id,
            bill_by_order_item,
        ) = _build_payout_lookups(
            allocations,
            payouts,
            bills,
            bill_lines,
        )

        total_amount = Decimal("0.00")
        paid_amount = Decimal("0.00")
        unpaid_amount = Decimal("0.00")

        paid_count = 0
        unpaid_count = 0
        legacy_count = 0

        entries = []

        for item in items:
            order = orders.get(
                str(item["order_id"])
            )

            if not order:
                raise HTTPException(
                    status_code=500,
                    detail=(
                        "An order required for the "
                        "vendor ledger could not be found."
                    ),
                )

            order_status = str(
                order.get("status") or ""
            ).lower()

            item_status = str(
                item.get("status") or ""
            ).lower()

            customer_payment_status = str(
                order.get("payment_status") or ""
            ).lower()

            currency = str(
                order.get("currency") or "INR"
            ).upper()

            # ------------------------------------------------
            # EXCLUDE INVALID / NON-SETTLABLE SALES
            # ------------------------------------------------

            if (
                order_status
                in EXCLUDED_ORDER_STATUSES
                or item_status
                in EXCLUDED_ITEM_STATUSES
                or customer_payment_status
                in EXCLUDED_PAYMENT_STATUSES
            ):
                continue

            # The current finance implementation is INR-based.
            if currency != "INR":
                continue

            # ------------------------------------------------
            # ADMIN-CALCULATED VENDOR AMOUNT
            # ------------------------------------------------
            #
            # DO NOT calculate:
            #
            # total_price - commission
            #
            # here.
            #
            # Admin already calculated and stored the
            # vendor's final payable amount.
            # ------------------------------------------------

            saved_net = item.get(
                "vendor_net_amount"
            )

            # Older orders may not have the immutable
            # vendor payable snapshot.
            #
            # Never calculate a new commission here.
            if saved_net is None:
                legacy_count += 1
                continue

            vendor_amount = _round_money(
                _decimal(saved_net)
            )

            if vendor_amount < 0:
                raise HTTPException(
                    status_code=500,
                    detail=(
                        "Negative vendor entitlement "
                        "found in order records."
                    ),
                )

            # ------------------------------------------------
            # PAYOUT STATUS
            # ------------------------------------------------

            payout_info = _get_order_item_payout(
                order_item_id=item["id"],
                vendor_amount=vendor_amount,
                allocation_by_order_item=(
                    allocation_by_order_item
                ),
                payout_by_id=payout_by_id,
                bill_by_order_item=bill_by_order_item,
            )

            payout_status = payout_info[
                "payout_status"
            ]

            total_amount += vendor_amount

            if payout_status == "paid":
                paid_amount += vendor_amount
                paid_count += 1
            else:
                unpaid_amount += vendor_amount
                unpaid_count += 1

            # ------------------------------------------------
            # VENDOR-FACING ENTRY
            # ------------------------------------------------
            #
            # IMPORTANT:
            #
            # We intentionally do NOT expose:
            #   total_price
            #   gross_sales
            #   admin_commission
            #   commission_percentage
            #   vendor_net_amount
            #
            # "amount" is the final amount payable to
            # the vendor.
            # ------------------------------------------------

            entries.append({
                "id": str(
                    item["id"]
                ),

                "order_item_id": str(
                    item["id"]
                ),

                "order_id": str(
                    item["order_id"]
                ),

                "order_number": order.get(
                    "order_number"
                ),

                "product_name": item.get(
                    "product_name"
                ),

                "quantity": item.get(
                    "quantity"
                ),

                "entry_type": "sale",

                "amount": _money(
                    vendor_amount
                ),

                "currency": "INR",

                "payment_status": payout_status,

                "payment_reference": (
                    payout_info[
                        "payment_reference"
                    ]
                ),

                "paid_at": (
                    payout_info[
                        "paid_at"
                    ]
                ),

                "payout_id": (
                    payout_info[
                        "payout_id"
                    ]
                ),

                "created_at": item.get(
                    "created_at"
                ),
            })

        entries.sort(
            key=lambda entry:
                entry.get("created_at") or "",
            reverse=True,
        )

        return {
            "entries": entries,

            "total_amount": _round_money(
                total_amount
            ),

            "paid_amount": _round_money(
                paid_amount
            ),

            "unpaid_amount": _round_money(
                unpaid_amount
            ),

            "paid_count": paid_count,

            "unpaid_count": unpaid_count,

            "legacy_count": legacy_count,
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception(
            "Vendor ledger calculation failed"
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "Unable to load vendor ledger."
            ),
        ) from exc


# ============================================================
# VENDOR EARNINGS HISTORY
# ============================================================

def list_vendor_ledger_entries(
    vendor_id: str,
) -> list[dict]:
    """
    Return the vendor's sales ledger.

    The vendor sees:
        - Order
        - Product
        - Quantity
        - Final vendor amount
        - Paid / Unpaid
        - Payment reference when paid
        - Paid date when paid

    The vendor does NOT see:
        - Gross sale
        - Admin commission
        - Commission percentage
        - Platform revenue
    """

    result = _calculate_vendor_ledger(
        vendor_id
    )

    return result["entries"]


# ============================================================
# VENDOR EARNINGS SUMMARY
# ============================================================

def get_vendor_earnings_summary(
    vendor_id: str,
) -> dict:
    """
    Return vendor-facing ledger totals.

    Payment status is based on Admin payout
    records, not customer order payment status.
    """

    result = _calculate_vendor_ledger(
        vendor_id
    )

    total_amount = _money(
        result["total_amount"]
    )

    paid_amount = _money(
        result["paid_amount"]
    )

    unpaid_amount = _money(
        result["unpaid_amount"]
    )

    return {
        # New vendor-facing summary.
        "total_amount": total_amount,

        "paid_amount": paid_amount,

        "unpaid_amount": unpaid_amount,

        "paid_sales": (
            result["paid_count"]
        ),

        "unpaid_sales": (
            result["unpaid_count"]
        ),

        "currency": "INR",

        # Existing compatibility fields.
        #
        # These are kept so existing Admin Finance
        # code does not immediately break.
        #
        # They do NOT expose commission.
        "ledger_entry_count": (
            result["paid_count"]
            + result["unpaid_count"]
        ),

        "net_ledger_amount": total_amount,

        "entry_type_totals": {
            "earning": total_amount,
        },

        "confirmed_earnings": total_amount,

        "projected_earnings": 0.0,

        "confirmed_order_items": (
            result["paid_count"]
            + result["unpaid_count"]
        ),

        "projected_order_items": 0,

        "unreconciled_legacy_items": (
            result["legacy_count"]
        ),

        "calculation_basis": (
            "admin_calculated_vendor_payable"
        ),

        "settlement_balance_verified": True,
    }
