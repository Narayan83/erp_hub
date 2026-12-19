"""Pydantic schemas for lodge accounting vouchers and cashbook statements."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AdvanceCollectionCreate(BaseModel):
    party_id: str
    voucher_date: date | None = None
    payment_mode_id: str
    amount: Decimal = Field(..., gt=Decimal("0"))
    narration: str | None = None


class PaymentVoucherCreate(BaseModel):
    voucher_date: date | None = None
    ledger_id: str
    counter_ledger_id: str
    party_id: str | None = None
    amount: Decimal = Field(..., gt=Decimal("0"))
    entry_type: Literal["receipt", "payment"] = "receipt"
    narration: str | None = None


class ContraPairCreate(BaseModel):
    """One balanced transfer: debit To ledger, credit From ledger."""

    from_ledger_id: str  # credit side
    to_ledger_id: str  # debit side
    amount: Decimal = Field(..., gt=Decimal("0"))
    debit_narration: str | None = None
    credit_narration: str | None = None

    @model_validator(mode="after")
    def _validate_ledgers(self):
        if self.from_ledger_id == self.to_ledger_id:
            raise ValueError("From and To ledgers must be different")
        return self


class ContraEntryCreate(BaseModel):
    voucher_date: date | None = None
    party_id: str | None = None
    narration: str | None = None
    # Legacy single-pair fields (kept for desktop / older clients)
    from_ledger_id: str | None = None
    to_ledger_id: str | None = None
    amount: Decimal | None = Field(None, gt=Decimal("0"))
    debit_narration: str | None = None
    credit_narration: str | None = None
    # Preferred: one or more debit/credit pairs in a single voucher
    pairs: list[ContraPairCreate] | None = None

    @model_validator(mode="after")
    def _normalize_pairs(self):
        if self.pairs:
            if len(self.pairs) < 1:
                raise ValueError("At least one contra pair is required")
            return self
        if self.from_ledger_id and self.to_ledger_id and self.amount is not None:
            self.pairs = [
                ContraPairCreate(
                    from_ledger_id=self.from_ledger_id,
                    to_ledger_id=self.to_ledger_id,
                    amount=self.amount,
                    debit_narration=self.debit_narration,
                    credit_narration=self.credit_narration,
                )
            ]
            return self
        raise ValueError("Provide pairs, or from_ledger_id / to_ledger_id / amount")


class AccountingVoucherRead(BaseModel):
    id: str
    voucher_no: str
    voucher_date: date
    source_type: str
    source_id: str
    party_id: str | None = None
    party_code: str | None = None
    narration: str | None = None

    model_config = {"from_attributes": True}


class PartyDepositBalanceRead(BaseModel):
    party_id: str
    party_code: str
    party_name: str | None = None
    balance: Decimal


class CashbookEntryRead(BaseModel):
    id: str
    voucher_id: str
    voucher_no: str
    voucher_date: date
    source_type: str
    source_id: str
    ledger_id: str
    ledger_code: str
    ledger_name: str
    payment_mode_id: str | None = None
    payment_mode_code: str | None = None
    payment_mode_name: str | None = None
    party_id: str | None = None
    party_code: str | None = None
    party_name: str | None = None
    narration: str | None = None
    line_narration: str | None = None
    debit_amount: Decimal
    credit_amount: Decimal
    running_balance: Decimal | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class DaybookPaymentModeSummary(BaseModel):
    payment_mode_id: str | None = None
    payment_mode_code: str
    payment_mode_name: str
    ledger_id: str | None = None
    amount: Decimal
    entry_count: int


class DaybookDateSummary(BaseModel):
    date: date
    amount: Decimal
    entry_count: int


class CashbookLedgerStatementRead(BaseModel):
    ledger_id: str
    ledger_code: str
    ledger_name: str
    from_date: date | None = None
    to_date: date | None = None
    opening_balance: Decimal
    total_debit: Decimal
    total_credit: Decimal
    closing_balance: Decimal
    entries: list[CashbookEntryRead]


class CashbookPartyAccountRead(BaseModel):
    party_id: str
    party_code: str
    party_name: str | None = None
    from_date: date | None = None
    to_date: date | None = None
    total_debit: Decimal
    total_credit: Decimal
    balance: Decimal
    deposit_balance: Decimal | None = None
    entries: list[CashbookEntryRead]


class CashbookDaybookRead(BaseModel):
    from_date: date | None = None
    to_date: date | None = None
    total_debit: Decimal
    total_credit: Decimal
    collection_total: Decimal = Decimal("0")
    by_payment_mode: list[DaybookPaymentModeSummary] = []
    by_date: list[DaybookDateSummary] = []
    entries: list[CashbookEntryRead]
    drilldown_payment_mode_id: str | None = None
    drilldown_payment_mode_name: str | None = None
