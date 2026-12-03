import logging
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import get_current_admin


logger = logging.getLogger(__name__)
from app.services.admin import dashboard_service as _admin_service

router = APIRouter(
    prefix="/admin/dashboard",
    tags=["Admin Dashboard"],
    dependencies=[Depends(get_current_admin)],
)

DASHBOARD_PAGE_SIZE = 1000
DASHBOARD_LOOKUP_SIZE = 100


def count_rows(table_name: str, filters: dict | None = None) -> int:
    return _admin_service.count_rows(table_name, filters)


def _read_rows(
    table_name: str,
    columns: str,
    date_from: date | None = None,
    date_before: date | None = None,
) -> list[dict]:
    return _admin_service._read_rows(table_name, columns, date_from, date_before)


def _load_rows_by_ids(
    table_name: str,
    columns: str,
    id_column: str,
    ids: list[str],
) -> list[dict]:
    return _admin_service._load_rows_by_ids(table_name, columns, id_column, ids)


def _month_key(value) -> str | None:
    return _admin_service._month_key(value)


def _month_starts(today: date, months: int) -> list[date]:
    return _admin_service._month_starts(today, months)


def _amount(value, label: str) -> Decimal:
    return _admin_service._amount(value, label)


@router.get("/summary")
def get_dashboard_summary(
    trend_days: int = Query(default=30, ge=7, le=90),
    finance_months: int = Query(default=6, ge=3, le=12),
):
    return _admin_service.get_dashboard_summary(trend_days, finance_months)
