import logging
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin
from app.core.supabase import supabase

logger = logging.getLogger(__name__)

DASHBOARD_PAGE_SIZE = 1000
DASHBOARD_LOOKUP_SIZE = 100


def count_rows(table_name: str, filters: dict | None = None) -> int:
    query = (
        supabase
        .table(table_name)
        .select("id", count="exact", head=True)
    )

    for column, value in (filters or {}).items():
        query = query.eq(column, value)

    return query.execute().count or 0


def _read_rows(
    table_name: str,
    columns: str,
    date_from: date | None = None,
    date_before: date | None = None,
) -> list[dict]:
    records = []
    offset = 0

    while True:
        query = (
            supabase.table(table_name)
            .select(columns)
            .order("created_at")
        )
        if date_from:
            query = query.gte("created_at", date_from.isoformat())
        if date_before:
            query = query.lt("created_at", date_before.isoformat())

        result = query.range(
            offset,
            offset + DASHBOARD_PAGE_SIZE - 1,
        ).execute()
        batch = result.data or []
        records.extend(batch)

        if len(batch) < DASHBOARD_PAGE_SIZE:
            return records
        offset += DASHBOARD_PAGE_SIZE


def _load_rows_by_ids(
    table_name: str,
    columns: str,
    id_column: str,
    ids: list[str],
) -> list[dict]:
    records = []
    for offset in range(0, len(ids), DASHBOARD_LOOKUP_SIZE):
        batch_ids = ids[offset:offset + DASHBOARD_LOOKUP_SIZE]
        result = (
            supabase.table(table_name)
            .select(columns)
            .in_(id_column, batch_ids)
            .execute()
        )
        records.extend(result.data or [])
    return records


def _month_key(value) -> str | None:
    if not value:
        return None
    value = str(value)
    return value[:7] if len(value) >= 7 else None


def _month_starts(today: date, months: int) -> list[date]:
    current_index = today.year * 12 + today.month - 1
    starts = []
    for offset in range(months - 1, -1, -1):
        month_index = current_index - offset
        year, month_zero_indexed = divmod(month_index, 12)
        starts.append(date(year, month_zero_indexed + 1, 1))
    return starts


def _amount(value, label: str) -> Decimal:
    try:
        amount = Decimal(str(value if value is not None else 0))
        if not amount.is_finite():
            raise ValueError
        return amount
    except (ValueError, TypeError, ArithmeticError) as exc:
        raise ValueError(f"Invalid {label} in dashboard data.") from exc


def get_dashboard_summary(
    trend_days: int = Query(default=30, ge=7, le=90),
    finance_months: int = Query(default=6, ge=3, le=12),
):
    today = date.today()
    trend_start = today - timedelta(days=trend_days - 1)
    finance_months_start = _month_starts(today, finance_months)[0]
    tomorrow = today + timedelta(days=1)

    try:
        orders_for_trend = _read_rows(
            "orders",
            "id,created_at",
            trend_start,
            tomorrow,
        )
        trend_counts = {
            (trend_start + timedelta(days=offset)).isoformat(): 0
            for offset in range(trend_days)
        }
        for order in orders_for_trend:
            order_day = str(order.get("created_at") or "")[:10]
            if order_day in trend_counts:
                trend_counts[order_day] += 1

        recent_order_result = (
            supabase.table("orders")
            .select(
                "id,order_number,customer_id,total_amount,currency,"
                "status,payment_status,created_at"
            )
            .order("created_at", desc=True)
            .limit(5)
            .execute()
        )
        recent_orders = recent_order_result.data or []
        customer_ids = list({
            str(order.get("customer_id"))
            for order in recent_orders
            if order.get("customer_id")
        })
        customers = _load_rows_by_ids(
            "profiles",
            "id,full_name",
            "id",
            customer_ids,
        )
        customers_by_id = {
            str(customer.get("id")): customer
            for customer in customers
        }
        for order in recent_orders:
            customer = customers_by_id.get(
                str(order.get("customer_id") or ""),
                {},
            )
            order["customer_name"] = customer.get("full_name") or "—"

        finance_items = _read_rows(
            "order_items",
            (
                "id,order_id,product_id,product_name,quantity,"
                "total_price,created_at"
            ),
            finance_months_start,
            tomorrow,
        )
        order_ids = list({
            str(item.get("order_id"))
            for item in finance_items
            if item.get("order_id")
        })
        related_orders = _load_rows_by_ids(
            "orders",
            "id,status,payment_status,currency",
            "id",
            order_ids,
        )
        orders_by_id = {
            str(order.get("id")): order
            for order in related_orders
        }
        finance_items = [
            item
            for item in finance_items
            if (
                str(orders_by_id.get(str(item.get("order_id")), {}).get("status") or "").lower()
                == "delivered"
                and str(orders_by_id.get(str(item.get("order_id")), {}).get("payment_status") or "").lower()
                == "paid"
                and str(orders_by_id.get(str(item.get("order_id")), {}).get("currency") or "INR").upper()
                == "INR"
            )
        ]

        product_ids = list({
            str(item.get("product_id"))
            for item in finance_items
            if item.get("product_id")
        })
        products = _load_rows_by_ids(
            "products",
            (
                "id,name,category_id,"
                "product_images(image_url,is_primary,sort_order)"
            ),
            "id",
            product_ids,
        )
        products_by_id = {
            str(product.get("id")): product
            for product in products
        }
        category_ids = list({
            str(product.get("category_id"))
            for product in products
            if product.get("category_id")
        })
        categories = _load_rows_by_ids(
            "categories",
            "id,name",
            "id",
            category_ids,
        )
        categories_by_id = {
            str(category.get("id")): category
            for category in categories
        }

        month_buckets = {}
        for month_start in _month_starts(today, finance_months):
            key = month_start.strftime("%Y-%m")
            month_buckets[key] = {
                "month": month_start.strftime("%b"),
                "gross_sales": Decimal("0.00"),
                "vendor_payouts": Decimal("0.00"),
            }

        category_sales: dict[str, Decimal] = {}
        category_names: dict[str, str] = {}
        product_sales: dict[str, dict] = {}
        for item in finance_items:
            month_key = _month_key(item.get("created_at"))
            amount = _amount(item.get("total_price"), "order item total")
            if month_key in month_buckets:
                month_buckets[month_key]["gross_sales"] += amount

            product_id = str(item.get("product_id") or "")
            product = products_by_id.get(product_id, {})
            product_images = product.get("product_images") or []
            if isinstance(product_images, dict):
                product_images = [product_images]
            primary_image = next(
                (
                    image
                    for image in product_images
                    if image.get("is_primary") and image.get("image_url")
                ),
                None,
            )
            if primary_image is None:
                primary_image = min(
                    (
                        image
                        for image in product_images
                        if image.get("image_url")
                    ),
                    key=lambda image: int(image.get("sort_order") or 0),
                    default=None,
                )
            category_id = str(product.get("category_id") or "")
            category = categories_by_id.get(category_id, {})
            category_name = str(
                category.get("name")
                or "Uncategorized"
            )
            category_key = category_id or "uncategorized"
            category_sales[category_key] = (
                category_sales.get(category_key, Decimal("0.00"))
                + amount
            )
            category_names[category_key] = category_name

            product_key = product_id or str(
                item.get("product_name") or "Unknown product"
            )
            product_entry = product_sales.setdefault(
                product_key,
                {
                    "name": (
                        item.get("product_name")
                        or product.get("name")
                        or "Unknown product"
                    ),
                    "quantity_sold": Decimal("0"),
                    "image_url": (
                        primary_image.get("image_url")
                        if primary_image
                        else None
                    ),
                },
            )
            product_entry["quantity_sold"] += _amount(
                item.get("quantity"),
                "product quantity",
            )

        ranked_categories = sorted(
            category_sales.items(),
            key=lambda entry: entry[1],
            reverse=True,
        )
        category_chart = [
            {
                "name": category_names[key],
                "value": float(value),
            }
            for key, value in ranked_categories[:5]
        ]
        if len(ranked_categories) > 5:
            category_chart.append({
                "name": "Others",
                "value": float(sum(
                    (value for _, value in ranked_categories[5:]),
                    Decimal("0.00"),
                )),
            })

        paid_payouts = _read_rows(
            "vendor_payouts",
            "amount,status,processed_at,created_at",
        )
        for payout in paid_payouts:
            if str(payout.get("status") or "").lower() != "paid":
                continue
            month_key = _month_key(
                payout.get("processed_at") or payout.get("created_at")
            )
            if month_key in month_buckets:
                month_buckets[month_key]["vendor_payouts"] += _amount(
                    payout.get("amount"),
                    "vendor payout",
                )

        paid_bills = _read_rows(
            "vendor_bills",
            "vendor_payable,status,paid_at,created_at",
        )
        for bill in paid_bills:
            if str(bill.get("status") or "").lower() != "paid":
                continue
            month_key = _month_key(
                bill.get("paid_at") or bill.get("created_at")
            )
            if month_key in month_buckets:
                month_buckets[month_key]["vendor_payouts"] += _amount(
                    bill.get("vendor_payable"),
                    "vendor bill payable",
                )

        shipped_count = sum(
            count_rows("orders", {"status": status})
            for status in ("shipped", "out_for_delivery", "partially_shipped")
        )
        summary = {
            "total_customers": count_rows(
                "profiles",
                {"role": "customer"},
            ),
            "total_vendors": count_rows("vendors"),
            "approved_vendors": count_rows(
                "vendors",
                {"status": "approved"},
            ),
            "pending_vendors": count_rows(
                "vendors",
                {"status": "pending"},
            ),
            "total_products": count_rows("products"),
            "active_products": count_rows(
                "products",
                {"status": "active"},
            ),
            "pending_products": count_rows(
                "products",
                {"status": "pending"},
            ),
            "total_orders": count_rows("orders"),
            "placed_orders": count_rows(
                "orders",
                {"status": "placed"},
            ),
            "processing_orders": count_rows(
                "orders",
                {"status": "processing"},
            ),
            "shipped_orders": shipped_count,
            "paid_orders": count_rows(
                "orders",
                {"payment_status": "paid"},
            ),
            "pending_payment_orders": count_rows(
                "orders",
                {"payment_status": "pending"},
            ),
            "order_trend": [
                {"date": day, "count": count}
                for day, count in trend_counts.items()
            ],
            "sales_by_category": category_chart,
            "order_flow": [
                {
                    "label": "Placed",
                    "value": count_rows("orders", {"status": "placed"}),
                },
                {
                    "label": "Processing",
                    "value": count_rows("orders", {"status": "processing"}),
                },
                {"label": "Shipped", "value": shipped_count},
                {
                    "label": "Paid",
                    "value": count_rows(
                        "orders",
                        {"payment_status": "paid"},
                    ),
                },
            ],
            "monthly_finance": [
                {
                    "month": bucket["month"],
                    "gross_sales": float(bucket["gross_sales"]),
                    "vendor_payouts": float(bucket["vendor_payouts"]),
                }
                for bucket in month_buckets.values()
            ],
            "top_products": [
                {
                    "name": item["name"],
                    "quantity_sold": float(item["quantity_sold"]),
                    "image_url": item["image_url"],
                }
                for item in sorted(
                    product_sales.values(),
                    key=lambda item: item["quantity_sold"],
                    reverse=True,
                )[:5]
            ],
            "recent_orders": [
                {
                    "id": order.get("id"),
                    "order_number": order.get("order_number"),
                    "customer_name": order.get("customer_name"),
                    "total_amount": order.get("total_amount"),
                    "currency": order.get("currency") or "INR",
                    "status": order.get("status"),
                    "payment_status": order.get("payment_status"),
                    "created_at": order.get("created_at"),
                }
                for order in recent_orders
            ],
        }
        return summary
    except Exception as exc:
        logger.exception("Failed to load dashboard statistics")
        raise HTTPException(
            status_code=500,
            detail="Unable to load dashboard statistics",
        ) from exc
