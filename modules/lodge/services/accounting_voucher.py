"""Accounting voucher service: party advance collection, payment voucher, contra entry, deposit balance."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from erp_core.models.masters import Party
from modules.lodge.services.cashbook_posting import (
    CashbookPostingService,
    next_accounting_voucher_no,
)
from modules.lodge.schemas.accounting import (
    AccountingVoucherRead,
    AdvanceCollectionCreate,
    ContraEntryCreate,
    PaymentVoucherCreate,
    PartyDepositBalanceRead,
)


class AccountingVoucherService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.posting = CashbookPostingService(session)

    async def _resolve_party(self, party_id: str) -> Party:
        party = (
            await self.session.execute(select(Party).where(Party.id == party_id))
        ).scalar_one_or_none()
        if not party or not party.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
        if (party.party_type or "").lower() not in ("customer", "both"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Advance / deposit requires a customer party",
            )
        return party

    async def collect_advance(self, data: AdvanceCollectionCreate) -> AccountingVoucherRead:
        party = await self._resolve_party(data.party_id)
        voucher_date = data.voucher_date or date.today()
        voucher_id = str(uuid4())
        voucher_no = await next_accounting_voucher_no(self.session, "advance", voucher_date)
        voucher = await self.posting.post_advance_collection(
            voucher_id=voucher_id,
            voucher_no=voucher_no,
            voucher_date=voucher_date,
            party_id=party.id,
            party_code=party.code,
            payment_mode_id=data.payment_mode_id,
            amount=Decimal(str(data.amount)),
            narration=data.narration,
        )
        return AccountingVoucherRead.model_validate(voucher)

    async def create_payment_voucher(self, data: PaymentVoucherCreate) -> AccountingVoucherRead:
        party = None
        party_code = None
        if data.party_id:
            party = await self._resolve_party(data.party_id)
            party_code = party.code

        voucher_date = data.voucher_date or date.today()
        voucher_id = str(uuid4())
        voucher_no = await next_accounting_voucher_no(self.session, "payment", voucher_date)
        voucher = await self.posting.post_payment_voucher(
            voucher_id=voucher_id,
            voucher_no=voucher_no,
            voucher_date=voucher_date,
            ledger_id=data.ledger_id,
            counter_ledger_id=data.counter_ledger_id,
            party_id=party.id if party else None,
            party_code=party_code,
            amount=Decimal(str(data.amount)),
            entry_type=data.entry_type,
            narration=data.narration,
        )
        return AccountingVoucherRead.model_validate(voucher)

    async def _resolve_any_party(self, party_id: str) -> Party:
        party = (
            await self.session.execute(select(Party).where(Party.id == party_id))
        ).scalar_one_or_none()
        if not party or not party.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Party not found")
        return party

    async def create_contra_entry(self, data: ContraEntryCreate) -> AccountingVoucherRead:
        party = None
        party_code = None
        if data.party_id:
            party = await self._resolve_any_party(data.party_id)
            party_code = party.code

        voucher_date = data.voucher_date or date.today()
        voucher_id = str(uuid4())
        voucher_no = await next_accounting_voucher_no(self.session, "contra", voucher_date)
        pairs = [
            {
                "from_ledger_id": p.from_ledger_id,
                "to_ledger_id": p.to_ledger_id,
                "amount": Decimal(str(p.amount)),
                "debit_narration": p.debit_narration,
                "credit_narration": p.credit_narration,
            }
            for p in (data.pairs or [])
        ]
        voucher = await self.posting.post_contra_entry(
            voucher_id=voucher_id,
            voucher_no=voucher_no,
            voucher_date=voucher_date,
            narration=data.narration,
            pairs=pairs,
            party_id=party.id if party else None,
            party_code=party_code,
        )
        return AccountingVoucherRead.model_validate(voucher)

    async def party_deposit_balance(
        self,
        *,
        party_id: str | None = None,
        party_code: str | None = None,
    ) -> PartyDepositBalanceRead:
        party = None
        if party_id:
            party = await self._resolve_party(party_id)
        elif party_code and party_code.strip():
            party = (
                await self.session.execute(
                    select(Party).where(Party.code == party_code.strip())
                )
            ).scalar_one_or_none()
            if not party or not party.is_active:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="party_id or party_code is required",
            )

        balance = await self.posting.get_party_deposit_balance(party.id)
        return PartyDepositBalanceRead(
            party_id=party.id,
            party_code=party.code,
            party_name=party.name,
            balance=balance,
        )
