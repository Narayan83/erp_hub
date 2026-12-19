from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from erp_core.models.cashbook import CashbookVoucher, CashbookVoucherLine
from erp_core.models.masters import Ledger, PaymentMode, Party

# System ledger keys required for lodge cashbook posting
CUST_DEPOSIT_LEDGER_SYSTEM_KEY = "PARTY_DEPOSIT"
PARTY_ACCOUNT_LEDGER_CODE = "PARTY-ACCOUNT"
ROOM_INCOME_LEDGER_CODE = "ROOM-INCOME"
FOOD_INCOME_LEDGER_CODE = "FOOD-INCOME"
HALL_INCOME_LEDGER_CODE = "HALL-INCOME"

# Accounting voucher number prefixes
ACCOUNTING_VOUCHER_PREFIXES = {"advance": "ADV", "payment": "PAY", "contra": "CNT"}

LEDGER_TYPE_OPENING = {
    "ASSET": "Dr",
    "EXPENSE": "Dr",
    "LIABILITY": "Cr",
    "INCOME": "Cr",
}


def signed_opening_balance(ledger: Ledger) -> Decimal:
    """Debit-positive opening used in cashbook / ledger statements."""
    amount = abs(Decimal(str(ledger.opening_balance or 0)))
    ltype = (ledger.ledger_type or "").upper()
    if ltype in ("LIABILITY", "INCOME") or (ledger.opening_type or "").upper() == "CR":
        if ltype in ("LIABILITY", "INCOME"):
            return -amount
        if (ledger.opening_type or "").upper() == "CR":
            return -amount
    return amount


def opening_type_for(ledger_type: str) -> str:
    return LEDGER_TYPE_OPENING.get((ledger_type or "ASSET").upper(), "Dr")


def _fy_tag(d: date) -> str:
    """Indian FY start year as 2-digit (Apr–Mar)."""
    year = d.year if d.month >= 4 else d.year - 1
    return f"{year % 100:02d}"


async def next_accounting_voucher_no(
    session: AsyncSession, kind: str, voucher_date: date | None = None
) -> str:
    """Simple sequential accounting voucher number: PREFIX-YYYYMMDD-0001."""
    prefix = ACCOUNTING_VOUCHER_PREFIXES.get((kind or "").lower(), "VCH")
    target = voucher_date or date.today()
    like = f"{prefix}-{target.strftime('%Y%m%d')}-%"
    result = await session.execute(
        select(func.count()).select_from(CashbookVoucher).where(CashbookVoucher.voucher_no.like(like))
    )
    seq = int(result.scalar() or 0) + 1
    return f"{prefix}-{target.strftime('%Y%m%d')}-{seq:04d}"


class CashbookPostingService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _require_ledger(self, code: str | None = None, system_key: str | None = None) -> Ledger:
        if system_key:
            ledger = (
                await self.session.execute(select(Ledger).where(Ledger.system_key == system_key))
            ).scalar_one_or_none()
        elif code:
            ledger = (
                await self.session.execute(select(Ledger).where(Ledger.code == code))
            ).scalar_one_or_none()
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Either code or system_key must be provided",
            )
        if not ledger or not ledger.is_active:
            identifier = system_key or code
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Required ledger '{identifier}' is not configured",
            )
        return ledger

    async def _require_ledger_by_id(self, ledger_id: str) -> Ledger:
        ledger = (
            await self.session.execute(select(Ledger).where(Ledger.id == ledger_id))
        ).scalar_one_or_none()
        if not ledger or not ledger.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ledger not found")
        return ledger

    async def _require_party(self, party_id: str) -> Party:
        party = await self.session.get(Party, party_id)
        if not party:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Party not found")
        return party

    async def deactivate_by_source(self, source_type: str, source_id: str) -> None:
        result = await self.session.execute(
            select(CashbookVoucher)
            .options(selectinload(CashbookVoucher.lines))
            .where(CashbookVoucher.source_type == source_type)
            .where(CashbookVoucher.source_id == source_id)
            .where(CashbookVoucher.is_active.is_(True))
        )
        for voucher in result.scalars().all():
            voucher.is_active = False
            for line in voucher.lines:
                line.is_active = False

    async def sum_party_deposit_balance(self, party_id: str) -> Decimal:
        deposit = await self._require_ledger(system_key=CUST_DEPOSIT_LEDGER_SYSTEM_KEY)
        stmt = (
            select(CashbookVoucherLine, CashbookVoucher)
            .join(CashbookVoucher, CashbookVoucherLine.voucher_id == CashbookVoucher.id)
            .where(CashbookVoucherLine.ledger_id == deposit.id)
            .where(CashbookVoucher.party_id == party_id)
            .where(CashbookVoucherLine.is_active.is_(True))
            .where(CashbookVoucher.is_active.is_(True))
        )
        result = await self.session.execute(stmt)
        total_debit = Decimal("0")
        total_credit = Decimal("0")
        for line, _v in result.all():
            total_debit += Decimal(str(line.debit_amount or 0))
            total_credit += Decimal(str(line.credit_amount or 0))
        return total_credit - total_debit

    async def get_party_deposit_balance(self, party_id: str) -> Decimal:
        return await self.sum_party_deposit_balance(party_id)

    async def post_lodge_advance(
        self,
        *,
        advance_id: str,
        receipt_number: str,
        voucher_date: date,
        payment_mode_id: str,
        amount: Decimal,
        guest_label: str | None = None,
        narration: str | None = None,
    ) -> CashbookVoucher | None:
        """Post lodge stay advance: Dr payment-mode ledger / Cr Guest Advance (CUST-DEPOSIT)."""
        amount = Decimal(str(amount or 0))
        if amount <= 0:
            return None
        mode = (
            await self.session.execute(select(PaymentMode).where(PaymentMode.id == payment_mode_id))
        ).scalar_one_or_none()
        if not mode or not mode.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payment mode not found")
        if mode.is_credit:
            return None
        if not mode.ledger_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Payment mode '{mode.name}' has no ledger mapped. "
                    "Configure the ledger in Payment Mode Creation."
                ),
            )

        await self.deactivate_by_source("lodge_advance", advance_id)
        deposit_ledger = await self._require_ledger(system_key=CUST_DEPOSIT_LEDGER_SYSTEM_KEY)
        label = guest_label or receipt_number
        voucher = CashbookVoucher(
            id=str(uuid4()),
            voucher_no=receipt_number,
            voucher_date=voucher_date,
            source_type="lodge_advance",
            source_id=advance_id,
            party_id=None,
            party_code=None,
            narration=narration or f"Lodge advance — {label}",
            is_active=True,
            lines=[
                CashbookVoucherLine(
                    ledger_id=mode.ledger_id,
                    payment_mode_id=mode.id,
                    debit_amount=amount,
                    credit_amount=Decimal("0"),
                    sort_order=0,
                    is_active=True,
                    narration=mode.name,
                ),
                CashbookVoucherLine(
                    ledger_id=deposit_ledger.id,
                    debit_amount=Decimal("0"),
                    credit_amount=amount,
                    sort_order=1,
                    is_active=True,
                ),
            ],
        )
        self.session.add(voucher)
        await self.session.flush()
        return voucher

    async def post_lodge_bill(
        self,
        *,
        bill_id: str,
        bill_number: str,
        bill_date: date,
        guest_id: str | None,
        guest_name: str | None,
        payment_entries: list[tuple[str, Decimal]],
        income_ledger_code: str,
        gross_amount: Decimal,
        net_amount: Decimal,
        advance_adjusted: Decimal = Decimal("0"),
    ) -> CashbookVoucher:
        """Post lodge final bill with income ledger (ROOM-INCOME, FOOD-INCOME, HALL-INCOME)."""
        income_ledger = await self._require_ledger(code=income_ledger_code)
        deposit_ledger = await self._require_ledger(system_key=CUST_DEPOSIT_LEDGER_SYSTEM_KEY)
        party_account_ledger = await self._require_ledger(code=PARTY_ACCOUNT_LEDGER_CODE)

        # Validate payment total matches net
        pay_total = sum((Decimal(str(a or 0)) for _m, a in payment_entries), Decimal("0"))
        if abs(pay_total - net_amount) > Decimal("0.01"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment total {pay_total:.2f} must equal net {net_amount:.2f}",
            )

        # Validate advance adjustment against guest deposit balance
        if advance_adjusted > 0:
            if not guest_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Guest is required when adjusting advance",
                )
            available = await self.get_party_deposit_balance(guest_id)
            if advance_adjusted > available + Decimal("0.01"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Insufficient guest advance balance. Available: {available:.2f}, "
                        f"requested adjustment: {advance_adjusted:.2f}"
                    ),
                )

        await self.deactivate_by_source("lodge_bill", bill_id)

        narration = f"Lodge Bill {bill_number}"
        if advance_adjusted > 0:
            narration = f"{narration} (Advance adjusted {advance_adjusted:.2f})"

        bill_value = net_amount + advance_adjusted
        if bill_value <= 0 and gross_amount > 0:
            bill_value = max(Decimal("0"), gross_amount)

        voucher = CashbookVoucher(
            id=str(uuid4()),
            voucher_no=bill_number,
            voucher_date=bill_date,
            source_type="lodge_bill",
            source_id=bill_id,
            party_id=guest_id,
            party_code=guest_name,
            narration=narration,
            is_active=True,
            lines=[],
        )
        self.session.add(voucher)
        await self.session.flush()

        sort_order = 0
        # Payment mode lines (Dr bank/cash ledgers)
        for mode_id, amount in payment_entries:
            amt = Decimal(str(amount or 0))
            if amt <= 0:
                continue
            mode = (
                await self.session.execute(select(PaymentMode).where(PaymentMode.id == mode_id))
            ).scalar_one_or_none()
            if not mode or not mode.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Payment mode not found: {mode_id}",
                )
            if mode.is_credit:
                continue
            if not mode.ledger_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Payment mode '{mode.name}' has no ledger mapped. "
                        "Configure the ledger in Payment Mode Creation."
                    ),
                )
            voucher.lines.append(
                CashbookVoucherLine(
                    ledger_id=mode.ledger_id,
                    payment_mode_id=mode.id,
                    debit_amount=amt,
                    credit_amount=Decimal("0"),
                    sort_order=sort_order,
                    is_active=True,
                    narration=mode.name,
                )
            )
            sort_order += 1

        # Advance adjustment (Dr CUST-DEPOSIT)
        if advance_adjusted > 0:
            voucher.lines.append(
                CashbookVoucherLine(
                    ledger_id=deposit_ledger.id,
                    debit_amount=advance_adjusted,
                    credit_amount=Decimal("0"),
                    sort_order=sort_order,
                    is_active=True,
                )
            )
            sort_order += 1

        # Income ledger (Cr income)
        voucher.lines.append(
            CashbookVoucherLine(
                ledger_id=income_ledger.id,
                debit_amount=Decimal("0"),
                credit_amount=bill_value,
                sort_order=sort_order,
                is_active=True,
            )
        )
        sort_order += 1

        # PARTY-ACCOUNT wash: Cr bill_value, Dr each payment + advance adjustment
        voucher.lines.append(
            CashbookVoucherLine(
                ledger_id=party_account_ledger.id,
                debit_amount=Decimal("0"),
                credit_amount=bill_value,
                sort_order=sort_order,
                is_active=True,
            )
        )
        sort_order += 1

        for mode_id, amount in payment_entries:
            amt = Decimal(str(amount or 0))
            if amt <= 0:
                continue
            mode = (
                await self.session.execute(select(PaymentMode).where(PaymentMode.id == mode_id))
            ).scalar_one_or_none()
            if mode and mode.is_credit:
                continue
            voucher.lines.append(
                CashbookVoucherLine(
                    ledger_id=party_account_ledger.id,
                    debit_amount=amt,
                    credit_amount=Decimal("0"),
                    sort_order=sort_order,
                    is_active=True,
                )
            )
            sort_order += 1

        if advance_adjusted > 0:
            voucher.lines.append(
                CashbookVoucherLine(
                    ledger_id=party_account_ledger.id,
                    debit_amount=advance_adjusted,
                    credit_amount=Decimal("0"),
                    sort_order=sort_order,
                    is_active=True,
                )
            )

        await self.session.flush()
        return voucher

    async def post_advance_collection(
        self,
        *,
        voucher_id: str,
        voucher_no: str,
        voucher_date: date,
        party_id: str,
        party_code: str,
        payment_mode_id: str,
        amount: Decimal,
        narration: str | None,
    ) -> CashbookVoucher:
        """Post party advance collection: Dr payment-mode ledger / Cr CUST-DEPOSIT (guest advance)."""
        amount = Decimal(str(amount or 0))
        if amount <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Amount must be greater than zero"
            )
        mode = (
            await self.session.execute(select(PaymentMode).where(PaymentMode.id == payment_mode_id))
        ).scalar_one_or_none()
        if not mode or not mode.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payment mode not found")
        if mode.is_credit:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Credit payment mode cannot collect advance"
            )
        if not mode.ledger_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Payment mode '{mode.name}' has no ledger mapped",
            )

        await self.deactivate_by_source("advance_collection", voucher_id)
        deposit_ledger = await self._require_ledger(system_key=CUST_DEPOSIT_LEDGER_SYSTEM_KEY)
        voucher = CashbookVoucher(
            id=voucher_id,
            voucher_no=voucher_no,
            voucher_date=voucher_date,
            source_type="advance_collection",
            source_id=voucher_id,
            party_id=party_id,
            party_code=party_code,
            narration=narration or f"Advance collection — {party_code}",
            is_active=True,
            lines=[
                CashbookVoucherLine(
                    ledger_id=mode.ledger_id,
                    payment_mode_id=mode.id,
                    debit_amount=amount,
                    credit_amount=Decimal("0"),
                    sort_order=0,
                    is_active=True,
                    narration=mode.name,
                ),
                CashbookVoucherLine(
                    ledger_id=deposit_ledger.id,
                    debit_amount=Decimal("0"),
                    credit_amount=amount,
                    sort_order=1,
                    is_active=True,
                ),
            ],
        )
        self.session.add(voucher)
        await self.session.flush()
        return voucher

    async def post_payment_voucher(
        self,
        *,
        voucher_id: str,
        voucher_no: str,
        voucher_date: date,
        ledger_id: str,
        counter_ledger_id: str,
        party_id: str | None,
        party_code: str | None,
        amount: Decimal,
        entry_type: str,
        narration: str | None,
    ) -> CashbookVoucher:
        """Post a payment / receipt voucher between two ledgers."""
        amount = Decimal(str(amount))
        ledger = await self._require_ledger_by_id(ledger_id)
        counter = await self._require_ledger_by_id(counter_ledger_id)
        entry = (entry_type or "receipt").strip().lower()

        if ledger.is_party_deposit and not party_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Customer is required when using a party deposit ledger",
            )

        if entry == "receipt":
            debit_ledger_id = counter.id
            credit_ledger_id = ledger.id
        else:
            debit_ledger_id = ledger.id
            credit_ledger_id = counter.id

        await self.deactivate_by_source("payment_voucher", voucher_id)
        voucher = CashbookVoucher(
            id=voucher_id,
            voucher_no=voucher_no,
            voucher_date=voucher_date,
            source_type="payment_voucher",
            source_id=voucher_id,
            party_id=party_id,
            party_code=party_code,
            narration=narration or f"Payment voucher {voucher_no}",
            is_active=True,
            lines=[
                CashbookVoucherLine(
                    ledger_id=debit_ledger_id,
                    debit_amount=amount,
                    credit_amount=Decimal("0"),
                    sort_order=0,
                    is_active=True,
                ),
                CashbookVoucherLine(
                    ledger_id=credit_ledger_id,
                    debit_amount=Decimal("0"),
                    credit_amount=amount,
                    sort_order=1,
                    is_active=True,
                ),
            ],
        )
        self.session.add(voucher)
        await self.session.flush()
        return voucher

    async def post_contra_entry(
        self,
        *,
        voucher_id: str,
        voucher_no: str,
        voucher_date: date,
        narration: str | None,
        pairs: list[dict],
        party_id: str | None = None,
        party_code: str | None = None,
    ) -> CashbookVoucher:
        """Post a contra entry with one or more debit/credit ledger pairs."""
        if not pairs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="At least one contra pair is required"
            )

        lines: list[CashbookVoucherLine] = []
        labels: list[str] = []
        sort_order = 0
        for pair in pairs:
            amt = Decimal(str(pair["amount"]))
            from_ledger = await self._require_ledger_by_id(pair["from_ledger_id"])
            to_ledger = await self._require_ledger_by_id(pair["to_ledger_id"])
            if from_ledger.id == to_ledger.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="From and To ledgers must be different",
                )
            labels.append(f"{from_ledger.code} → {to_ledger.code}")
            pair_label = f"Contra {from_ledger.code} → {to_ledger.code}"
            # Dr To ledger, Cr From ledger
            lines.append(
                CashbookVoucherLine(
                    ledger_id=to_ledger.id,
                    debit_amount=amt,
                    credit_amount=Decimal("0"),
                    narration=pair.get("debit_narration") or pair_label,
                    sort_order=sort_order,
                    is_active=True,
                )
            )
            sort_order += 1
            lines.append(
                CashbookVoucherLine(
                    ledger_id=from_ledger.id,
                    debit_amount=Decimal("0"),
                    credit_amount=amt,
                    narration=pair.get("credit_narration") or pair_label,
                    sort_order=sort_order,
                    is_active=True,
                )
            )
            sort_order += 1

        header = narration or ("Contra " + "; ".join(labels[:3]))
        if party_code:
            header = f"{header} ({party_code})"

        await self.deactivate_by_source("contra_entry", voucher_id)
        voucher = CashbookVoucher(
            id=voucher_id,
            voucher_no=voucher_no,
            voucher_date=voucher_date,
            source_type="contra_entry",
            source_id=voucher_id,
            party_id=party_id,
            party_code=party_code,
            narration=header,
            is_active=True,
            lines=lines,
        )
        self.session.add(voucher)
        await self.session.flush()
        return voucher