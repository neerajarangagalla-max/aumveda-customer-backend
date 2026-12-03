from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.core.security import get_current_admin

from app.services.vendor.earnings_service import (
    get_vendor_earnings_summary,
)
from app.services.vendor.payout_service import (
    list_vendor_payouts as list_vendor_payout_records,
)


logger = logging.getLogger(__name__)
FINANCE_READ_PAGE_SIZE = 500
FINANCE_LOOKUP_BATCH_SIZE = 100
from app.services.admin import finance_service as _admin_service

router = APIRouter(
    prefix="/admin/finance",
    tags=["Admin Finance"],
    dependencies=[Depends(get_current_admin)],
)


class VendorPayoutCreate(BaseModel):
    vendor_id: UUID
    amount: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2,
    )
    payment_reference: str = Field(
        min_length=1,
        max_length=255,
    )
    order_item_ids: list[UUID] = Field(
        min_length=1,
        max_length=100,
    )

    @field_validator("payment_reference")
    @classmethod
    def normalize_payment_reference(cls, value: str) -> str:
        reference = value.strip()
        if not reference:
            raise ValueError("A transfer reference is required.")
        return reference

    @field_validator("order_item_ids")
    @classmethod
    def require_unique_order_items(
        cls,
        value: list[UUID],
    ) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("An order can only be selected once.")
        return value


class VendorBillCreate(BaseModel):
    vendor_id: UUID
    date_from: date
    date_to: date

    @field_validator("date_to")
    @classmethod
    def validate_date_range(
        cls,
        value: date,
        info: ValidationInfo,
    ):
        date_from = info.data.get("date_from")
        if date_from and value < date_from:
            raise ValueError("The start date must be on or before the end date.")
        return value


class VendorBillStatusUpdate(BaseModel):
    status: Literal["paid", "unpaid"]


def get_vendor_payout_balance(vendor_id: str) -> dict:
    return _admin_service.get_vendor_payout_balance(vendor_id)


def list_table_records(
    table_name: str,
    limit: int,
    offset: int,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    vendor_ids: list[str] | None = None,
    order_by: str | None = None,
):
    return _admin_service.list_table_records(table_name, limit, offset, status, date_from, date_to, vendor_ids, order_by)


def _read_all_finance_rows(
    table_name: str,
    columns: str,
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict]:
    return _admin_service._read_all_finance_rows(table_name, columns, date_from, date_to)


def _load_finance_rows_by_ids(
    table_name: str,
    columns: str,
    id_column: str,
    ids: list[str],
) -> list[dict]:
    return _admin_service._load_finance_rows_by_ids(table_name, columns, id_column, ids)


def _get_payout_allocations() -> list[dict]:
    return _admin_service._get_payout_allocations()


def _get_vendor_bill_lines() -> list[dict]:
    return _admin_service._get_vendor_bill_lines()


def _finance_decimal(value, field_name: str) -> Decimal:
    return _admin_service._finance_decimal(value, field_name)


def _get_completed_finance_entries(
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict]:
    return _admin_service._get_completed_finance_entries(date_from, date_to)


def _get_vendor_ledger_entries(
    date_from: date | None = None,
    date_to: date | None = None,
) -> list[dict]:
    return _admin_service._get_vendor_ledger_entries(date_from, date_to)


def _calculate_vendor_ledger_totals(entries: list[dict]) -> dict:
    return _admin_service._calculate_vendor_ledger_totals(entries)


@router.get("/summary")
def get_finance_summary(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
):
    return _admin_service.get_finance_summary(date_from, date_to)


@router.get("/payments")
def list_payments(
    status: str | None = None,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_payments(status, date_from, date_to, limit, offset)


@router.get("/refunds")
def list_refunds(
    status: str | None = None,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_refunds(status, date_from, date_to, limit, offset)


@router.get("/vendor-ledger")
def list_vendor_ledger_entries(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    vendor_id_filter: UUID | None = Query(default=None, alias="vendor_id"),
    vendor_name: str | None = Query(default=None, max_length=100),
    entry_type: str = Query(default="all"),
    billing_status: str = Query(default="all"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_vendor_ledger_entries(date_from, date_to, vendor_id_filter, vendor_name, entry_type, billing_status, limit, offset)


@router.post("/vendor-bills", status_code=201)
def create_vendor_bill(
    payload: VendorBillCreate,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.create_vendor_bill(payload, current_admin)


@router.patch("/vendor-bills/{bill_id}/status")
def update_vendor_bill_status(
    bill_id: UUID,
    payload: VendorBillStatusUpdate,
):
    return _admin_service.update_vendor_bill_status(bill_id, payload)


@router.post("/vendor-bills/{bill_id}/send")
def send_vendor_bill_to_vendor(
    bill_id: UUID,
):
    return _admin_service.send_vendor_bill_to_vendor(bill_id)


@router.get("/vendor-payouts")
def list_vendor_payouts(
    status: str | None = None,
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    vendor_name: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.list_vendor_payouts(status, date_from, date_to, vendor_name, limit, offset)


@router.get("/vendor-payouts/overview")
def get_vendor_payout_overview(
    status: str | None = None,
    vendor_id_filter: UUID | None = Query(default=None, alias="vendor_id"),
    vendor_name: str | None = Query(default=None, max_length=100),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return _admin_service.get_vendor_payout_overview(status, vendor_id_filter, vendor_name, date_from, date_to, limit, offset)


@router.get("/vendor-payouts/settlements/{settlement_id}")
def get_vendor_payout_settlement_detail(
    settlement_id: str,
):
    return _admin_service.get_vendor_payout_settlement_detail(settlement_id)


@router.get("/vendor-payouts/eligibility/{vendor_id}")
def get_vendor_payout_eligibility(
    vendor_id: UUID,
):
    return _admin_service.get_vendor_payout_eligibility(vendor_id)


@router.post("/vendor-payouts", status_code=201)
def create_vendor_payout(
    payload: VendorPayoutCreate,
    current_admin=Depends(get_current_admin),
):
    return _admin_service.create_vendor_payout(payload, current_admin)
