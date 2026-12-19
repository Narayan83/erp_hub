"""Lodge cashbook / accounting voucher endpoints: advance collection, payment voucher, contra entry, deposit balance."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.api.deps import get_current_user, get_session
from erp_core.models.auth import User
from modules.lodge.services.accounting_voucher import AccountingVoucherService
from modules.lodge.schemas.accounting import (
    AdvanceCollectionCreate,
    AccountingVoucherRead,
    ContraEntryCreate,
    PartyDepositBalanceRead,
    PaymentVoucherCreate,
)

router = APIRouter()


@router.post("/advance", response_model=AccountingVoucherRead, status_code=201)
async def collect_advance(
    data: AdvanceCollectionCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await AccountingVoucherService(session).collect_advance(data)


@router.post("/payment", response_model=AccountingVoucherRead, status_code=201)
async def create_payment_voucher(
    data: PaymentVoucherCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await AccountingVoucherService(session).create_payment_voucher(data)


@router.post("/contra", response_model=AccountingVoucherRead, status_code=201)
async def create_contra_entry(
    data: ContraEntryCreate,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await AccountingVoucherService(session).create_contra_entry(data)


@router.get("/party-deposit", response_model=PartyDepositBalanceRead)
async def party_deposit_balance(
    party_id: str | None = Query(None),
    party_code: str | None = Query(None),
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    return await AccountingVoucherService(session).party_deposit_balance(
        party_id=party_id, party_code=party_code
    )
