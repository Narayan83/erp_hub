import math
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from modules.hospital.hms.models.patient import Patient
from modules.hospital.hms.models.user import User
from modules.hospital.hms.models.pharmacy import (
    PharmacyPurchaseBill,
    PharmacyPurchaseBillLine,
    PharmacySaleBill,
    PharmacySaleBillLine,
)
from modules.hospital.hms.repositories.pharmacy import PharmacyItemRepository, PharmacySupplierRepository
from modules.hospital.hms.repositories.pharmacy_bills import (
    PharmacyPurchaseBillRepository,
    PharmacySaleBillRepository,
    list_active_items,
    purchased_qty_by_item,
    returnable_sale_batches_for_item,
    sales_summary_by_item,
    schedule_h_sales,
    sold_qty_by_item,
    stock_batches_for_item,
)
from modules.hospital.hms.schemas.common import PaginatedResponse
from modules.hospital.hms.schemas.pharmacy import (
    PharmacyBillRegisterRow,
    PharmacyIndentCreate,
    PharmacyLastBillInfo,
    PharmacyPurchaseBillCreate,
    PharmacyPurchaseBillRead,
    PharmacyBatchStock,
    PharmacySalesRegisterRow,
    PharmacySalesSummaryRow,
    PharmacySaleBillCreate,
    PharmacySaleBillRead,
    PharmacyScheduleHRow,
    PharmacyStockLookup,
    PharmacyStockRow,
)
from modules.hospital.hms.services.audit import menu_label, record_audit
from modules.hospital.hms.services.bill_number import BillNumberService


class PharmacyBillService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.sale_repo = PharmacySaleBillRepository(session)
        self.purchase_repo = PharmacyPurchaseBillRepository(session)
        self.item_repo = PharmacyItemRepository(session)
        self.supplier_repo = PharmacySupplierRepository(session)
        self.number_svc = BillNumberService(session)

    async def last_sale_bill_info(self, bill_kind: str = "sale") -> PharmacyLastBillInfo:
        last_no = await self.sale_repo.get_last_bill_no(bill_kind)
        return PharmacyLastBillInfo(last_bill_no=last_no, next_preview="Auto on Save")

    async def last_purchase_bill_info(
        self, bill_kind: str = "purchase"
    ) -> PharmacyLastBillInfo:
        last_no = await self.purchase_repo.get_last_bill_no(bill_kind)
        return PharmacyLastBillInfo(last_bill_no=last_no, next_preview="Auto on Save")

    async def stock_lookup(self, code: str, item_type: str = "MD") -> PharmacyStockLookup:
        item = await self.item_repo.get_by_code(item_type.upper(), code.strip().upper())
        if not item or not item.is_active:
            matches = await self.item_repo.search(item_type.upper(), code, limit=1)
            item = matches[0] if matches else None
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
        purchased = await purchased_qty_by_item(self.session)
        sold = await sold_qty_by_item(self.session)
        stock_qty = purchased.get(item.id, 0) - sold.get(item.id, 0)
        return PharmacyStockLookup(
            item_id=item.id,
            item_code=item.code,
            item_name=item.name,
            stock_qty=stock_qty,
            rate=item.sale_rate,
        )

    async def stock_batches(self, code: str, item_type: str = "MD") -> list[PharmacyBatchStock]:
        item = await self.item_repo.get_by_code(item_type.upper(), code.strip().upper())
        if not item or not item.is_active:
            matches = await self.item_repo.search(item_type.upper(), code, limit=1)
            item = matches[0] if matches else None
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
        sale_rate = item.sale_rate
        rows: list[PharmacyBatchStock] = []
        for entry in await stock_batches_for_item(self.session, item.id):
            factor = self._pack_factor(item, entry.get("factor"))
            unit_mrp = self._unit_mrp(entry.get("mrp"), factor)
            rate = unit_mrp if unit_mrp > 0 else (sale_rate if sale_rate is not None else entry.get("purchase_rate"))
            rows.append(
                PharmacyBatchStock(
                    batch_no=entry.get("batch_no"),
                    expiry_date=entry.get("expiry_date"),
                    stock_qty=int(entry.get("stock_qty") or 0),
                    rate=rate,
                    mrp=unit_mrp,
                    factor=factor,
                )
            )
        return rows

    async def returnable_sale_batches(
        self, code: str, item_type: str = "MD"
    ) -> list[PharmacyBatchStock]:
        item = await self.item_repo.get_by_code(item_type.upper(), code.strip().upper())
        if not item or not item.is_active:
            matches = await self.item_repo.search(item_type.upper(), code, limit=1)
            item = matches[0] if matches else None
        if not item or not item.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
        rows: list[PharmacyBatchStock] = []
        for row in await returnable_sale_batches_for_item(self.session, item.id):
            factor = self._pack_factor(item, row.get("factor"))
            unit_mrp = Decimal(str(row.get("mrp") or 0))
            rows.append(
                PharmacyBatchStock(
                    batch_no=row.get("batch_no"),
                    expiry_date=row.get("expiry_date"),
                    stock_qty=int(row.get("stock_qty") or 0),
                    rate=unit_mrp if unit_mrp > 0 else row.get("rate"),
                    mrp=unit_mrp,
                    factor=factor,
                )
            )
        return rows

    async def create_sale_bill(
        self, data: PharmacySaleBillCreate, user: User | None = None, menu_code: str | None = None
    ) -> PharmacySaleBillRead:
        bill_kind = (data.bill_kind or "sale").strip().lower()
        if bill_kind not in {"sale", "return"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bill kind")
        bill_date = data.bill_date or date.today()
        patient_name = data.patient_name
        if data.patient_id:
            patient = await self.session.get(Patient, data.patient_id)
            if patient:
                patient_name = patient_name or patient.full_name

        lines_data = await self._resolve_sale_lines(data.lines)
        if bill_kind == "return":
            await self._check_returnable_sale(lines_data)
        gross, discount, round_off, net = self._bill_totals(lines_data, data, sale_rounding=True)

        bill_no = await self.number_svc.generate_pharmacy_sale_bill_no(bill_date)
        bill = PharmacySaleBill(
            bill_no=bill_no,
            bill_date=bill_date,
            patient_id=data.patient_id,
            patient_name=patient_name,
            doctor_id=data.doctor_id,
            doctor_name=(data.doctor_name or "").strip() or None,
            scheme=(data.scheme or "").strip() or None,
            payment_mode_id=data.payment_mode_id,
            is_cash=data.is_cash,
            gross_amount=gross,
            discount_amount=discount,
            round_off=round_off,
            net_amount=net,
            address1=(data.address1 or "").strip() or None,
            address2=(data.address2 or "").strip() or None,
            address3=(data.address3 or "").strip() or None,
            remarks=(
                f"SALES RETURN. {data.remarks}" if bill_kind == "return" and data.remarks
                else "SALES RETURN" if bill_kind == "return"
                else data.remarks
            ),
            bill_kind=bill_kind,
        )
        self.session.add(bill)
        await self.session.flush()

        for index, line in enumerate(lines_data):
            item = line["item"]
            self.session.add(
                PharmacySaleBillLine(
                    bill_id=bill.id,
                    item_id=item.id,
                    item_code=item.code,
                    item_name=item.name,
                    unit=item.unit,
                    schedule=item.schedule,
                    nos=line["nos"],
                    factor=line["factor"],
                    batch_no=line.get("batch_no"),
                    expiry_date=line.get("expiry_date"),
                    mrp=line["mrp"],
                    rate=line["rate"],
                    quantity=line["quantity"],
                    tax_percent=line["tax_percent"],
                    tax_amount=line["tax_amount"],
                    amount=line["amount"],
                    line_discount_percent=line["line_discount_percent"],
                    line_discount_amount=line["line_discount_amount"],
                    line_net=line["line_net"],
                    user1=line.get("user1"),
                    sort_order=index,
                )
            )
        await self.session.flush()
        saved = await self.sale_repo.get_with_lines(bill.id)
        await self._audit_bill(
            user, "CREATE", menu_code, "pharmacy_sale_bill", saved, {"after": self._bill_snapshot(saved)}
        )
        return PharmacySaleBillRead.model_validate(saved)

    async def create_purchase_bill(
        self, data: PharmacyPurchaseBillCreate, user: User | None = None, menu_code: str | None = None
    ) -> PharmacyPurchaseBillRead:
        bill_kind = (data.bill_kind or "purchase").strip().lower()
        if bill_kind not in {"purchase", "return"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bill kind")

        if data.supplier_id:
            supplier = await self.supplier_repo.get_by_id(data.supplier_id)
            if not supplier or not supplier.is_active:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid supplier")

        bill_date = data.bill_date or date.today()
        lines_data = await self._resolve_sale_lines(
            data.lines, default_rate_field="purchase_rate", purchase_discounts=True, pack_pricing=True
        )

        if bill_kind == "return":
            await self._check_purchase_return(lines_data)

        gross, discount, round_off, net = self._bill_totals(lines_data, data, sale_rounding=False)
        bill_no = await self.number_svc.generate_pharmacy_purchase_bill_no(bill_date)
        if bill_kind == "return" and not bill_no.upper().startswith("PR"):
            # Keep same series; mark in remarks for clarity.
            pass
        remarks = data.remarks
        if bill_kind == "return":
            prefix = "PURCHASE RETURN"
            remarks = f"{prefix}. {remarks}" if remarks else prefix

        bill = PharmacyPurchaseBill(
            bill_no=bill_no,
            bill_date=bill_date,
            supplier_id=data.supplier_id,
            invoice_no=data.invoice_no,
            gross_amount=gross,
            discount_amount=discount,
            special_discount_amount=sum(
                (line["special_discount_amount"] for line in lines_data), Decimal("0")
            ),
            cash_discount_amount=sum(
                (line["cash_discount_amount"] for line in lines_data), Decimal("0")
            ),
            round_off=round_off,
            net_amount=net,
            remarks=remarks,
            bill_kind=bill_kind,
        )
        self.session.add(bill)
        await self.session.flush()

        for index, line in enumerate(lines_data):
            self.session.add(
                PharmacyPurchaseBillLine(
                    bill_id=bill.id,
                    item_id=line["item"].id,
                    item_code=line["item"].code,
                    item_name=line["item"].name,
                    unit=line["item"].unit,
                    mrp=line["mrp"],
                    rate=line["rate"],
                    quantity=line["quantity"],
                    nos=line["nos"],
                    factor=line["factor"],
                    tax_percent=line["tax_percent"],
                    tax_amount=line["tax_amount"],
                    amount=line["amount"],
                    line_discount_percent=line["line_discount_percent"],
                    line_discount_amount=line["line_discount_amount"],
                    special_discount_percent=line["special_discount_percent"],
                    special_discount_amount=line["special_discount_amount"],
                    cash_discount_percent=line["cash_discount_percent"],
                    cash_discount_amount=line["cash_discount_amount"],
                    line_net=line["line_net"],
                    user1=line.get("user1"),
                    batch_no=line.get("batch_no"),
                    expiry_date=line.get("expiry_date"),
                    sort_order=index,
                )
            )
        await self.session.flush()
        saved = await self.purchase_repo.get_with_lines(bill.id)
        await self._audit_bill(
            user, "CREATE", menu_code, "pharmacy_purchase_bill", saved, {"after": self._bill_snapshot(saved)}
        )
        return PharmacyPurchaseBillRead.model_validate(saved)

    async def create_indent(self, data: PharmacyIndentCreate) -> PharmacySaleBillRead:
        """Issue medicines to a ward (reduces pharmacy stock like an internal sale)."""
        ward = (data.ward_name or "").strip()
        if not ward:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ward is required")

        # Validate stock before issuing.
        purchased = await purchased_qty_by_item(self.session)
        sold = await sold_qty_by_item(self.session)
        for line in data.lines:
            item = await self.item_repo.get_by_id(line.item_id)
            if not item or not item.is_active:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid item")
            stock = purchased.get(item.id, 0) - sold.get(item.id, 0)
            if line.quantity > stock:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient stock for {item.code} (available {stock}, indent {line.quantity})",
                )

        remarks = data.remarks.strip() if data.remarks else ""
        remarks = f"INDENT|{ward}" + (f"|{remarks}" if remarks else "")
        sale_data = PharmacySaleBillCreate(
            patient_name=f"INDENT — {ward}",
            is_cash=False,
            remarks=remarks,
            bill_date=data.bill_date,
            lines=data.lines,
        )
        return await self.create_sale_bill(sale_data)

    async def get_sale_bill(self, bill_id: str) -> PharmacySaleBillRead:
        bill = await self.sale_repo.get_with_lines(bill_id)
        if not bill:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale bill not found")
        return PharmacySaleBillRead.model_validate(bill)

    async def get_purchase_bill(self, bill_id: str) -> PharmacyPurchaseBillRead:
        bill = await self.purchase_repo.get_with_lines(bill_id)
        if not bill:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase bill not found")
        return PharmacyPurchaseBillRead.model_validate(bill)

    async def update_sale_bill(
        self,
        bill_id: str,
        data: PharmacySaleBillCreate,
        user: User | None = None,
        menu_code: str | None = None,
    ) -> PharmacySaleBillRead:
        bill = await self.sale_repo.get_with_lines(bill_id)
        if not bill:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale bill not found")
        before = self._bill_snapshot(bill)
        bill_kind = bill.bill_kind

        bill_date = data.bill_date or date.today()
        patient_name = data.patient_name
        if data.patient_id:
            patient = await self.session.get(Patient, data.patient_id)
            if patient:
                patient_name = patient_name or patient.full_name

        lines_data = await self._resolve_sale_lines(data.lines)
        if bill_kind == "return":
            await self._check_returnable_sale(lines_data, own_bill=bill)
        gross, discount, round_off, net = self._bill_totals(lines_data, data, sale_rounding=True)

        bill.bill_date = bill_date
        bill.patient_id = data.patient_id
        bill.patient_name = patient_name
        bill.doctor_id = data.doctor_id
        bill.doctor_name = (data.doctor_name or "").strip() or None
        bill.scheme = (data.scheme or "").strip() or None
        bill.payment_mode_id = data.payment_mode_id
        bill.is_cash = data.is_cash
        bill.gross_amount = gross
        bill.discount_amount = discount
        bill.round_off = round_off
        bill.net_amount = net
        bill.address1 = (data.address1 or "").strip() or None
        bill.address2 = (data.address2 or "").strip() or None
        bill.address3 = (data.address3 or "").strip() or None
        bill.remarks = (
            f"SALES RETURN. {data.remarks}" if bill_kind == "return" and data.remarks
            else "SALES RETURN" if bill_kind == "return"
            else data.remarks
        )

        for old_line in list(bill.lines):
            await self.session.delete(old_line)
        await self.session.flush()
        for index, line in enumerate(lines_data):
            item = line["item"]
            self.session.add(
                PharmacySaleBillLine(
                    bill_id=bill.id,
                    item_id=item.id,
                    item_code=item.code,
                    item_name=item.name,
                    unit=item.unit,
                    schedule=item.schedule,
                    nos=line["nos"],
                    factor=line["factor"],
                    batch_no=line.get("batch_no"),
                    expiry_date=line.get("expiry_date"),
                    mrp=line["mrp"],
                    rate=line["rate"],
                    quantity=line["quantity"],
                    tax_percent=line["tax_percent"],
                    tax_amount=line["tax_amount"],
                    amount=line["amount"],
                    line_discount_percent=line["line_discount_percent"],
                    line_discount_amount=line["line_discount_amount"],
                    line_net=line["line_net"],
                    user1=line.get("user1"),
                    sort_order=index,
                )
            )
        await self.session.flush()
        saved = await self.sale_repo.get_with_lines(bill.id)
        await self._audit_bill(
            user,
            "UPDATE",
            menu_code,
            "pharmacy_sale_bill",
            saved,
            {"before": before, "after": self._bill_snapshot(saved)},
        )
        return PharmacySaleBillRead.model_validate(saved)

    async def delete_sale_bill(
        self, bill_id: str, user: User | None = None, menu_code: str | None = None
    ) -> PharmacySaleBillRead:
        bill = await self.sale_repo.get_with_lines(bill_id)
        if not bill:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sale bill not found")
        before = self._bill_snapshot(bill)
        saved = PharmacySaleBillRead.model_validate(bill)
        bill.is_active = False
        await self.session.flush()
        await self._audit_bill(user, "DELETE", menu_code, "pharmacy_sale_bill", bill, {"before": before})
        return saved

    async def update_purchase_bill(
        self,
        bill_id: str,
        data: PharmacyPurchaseBillCreate,
        user: User | None = None,
        menu_code: str | None = None,
    ) -> PharmacyPurchaseBillRead:
        bill = await self.purchase_repo.get_with_lines(bill_id)
        if not bill:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase bill not found")
        before = self._bill_snapshot(bill)
        bill_kind = bill.bill_kind

        if data.supplier_id:
            supplier = await self.supplier_repo.get_by_id(data.supplier_id)
            if not supplier or not supplier.is_active:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid supplier")

        bill_date = data.bill_date or date.today()
        lines_data = await self._resolve_sale_lines(
            data.lines, default_rate_field="purchase_rate", purchase_discounts=True, pack_pricing=True
        )
        if bill_kind == "return":
            await self._check_purchase_return(lines_data, own_bill=bill)
        gross, discount, round_off, net = self._bill_totals(lines_data, data, sale_rounding=False)

        remarks = data.remarks
        if bill_kind == "return":
            prefix = "PURCHASE RETURN"
            remarks = f"{prefix}. {remarks}" if remarks else prefix

        bill.bill_date = bill_date
        bill.supplier_id = data.supplier_id
        bill.invoice_no = data.invoice_no
        bill.gross_amount = gross
        bill.discount_amount = discount
        bill.special_discount_amount = sum(
            (line["special_discount_amount"] for line in lines_data), Decimal("0")
        )
        bill.cash_discount_amount = sum(
            (line["cash_discount_amount"] for line in lines_data), Decimal("0")
        )
        bill.round_off = round_off
        bill.net_amount = net
        bill.remarks = remarks

        for old_line in list(bill.lines):
            await self.session.delete(old_line)
        await self.session.flush()
        for index, line in enumerate(lines_data):
            self.session.add(
                PharmacyPurchaseBillLine(
                    bill_id=bill.id,
                    item_id=line["item"].id,
                    item_code=line["item"].code,
                    item_name=line["item"].name,
                    unit=line["item"].unit,
                    mrp=line["mrp"],
                    rate=line["rate"],
                    quantity=line["quantity"],
                    nos=line["nos"],
                    factor=line["factor"],
                    tax_percent=line["tax_percent"],
                    tax_amount=line["tax_amount"],
                    amount=line["amount"],
                    line_discount_percent=line["line_discount_percent"],
                    line_discount_amount=line["line_discount_amount"],
                    special_discount_percent=line["special_discount_percent"],
                    special_discount_amount=line["special_discount_amount"],
                    cash_discount_percent=line["cash_discount_percent"],
                    cash_discount_amount=line["cash_discount_amount"],
                    line_net=line["line_net"],
                    user1=line.get("user1"),
                    batch_no=line.get("batch_no"),
                    expiry_date=line.get("expiry_date"),
                    sort_order=index,
                )
            )
        await self.session.flush()
        saved = await self.purchase_repo.get_with_lines(bill.id)
        party_name = None
        if saved.supplier_id:
            supplier = await self.supplier_repo.get_by_id(saved.supplier_id)
            party_name = supplier.name if supplier else None
        await self._audit_bill(
            user,
            "UPDATE",
            menu_code,
            "pharmacy_purchase_bill",
            saved,
            {
                "before": before,
                "after": self._bill_snapshot(saved, party_name=party_name),
            },
        )
        return PharmacyPurchaseBillRead.model_validate(saved)

    async def delete_purchase_bill(
        self, bill_id: str, user: User | None = None, menu_code: str | None = None
    ) -> PharmacyPurchaseBillRead:
        bill = await self.purchase_repo.get_with_lines(bill_id)
        if not bill:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Purchase bill not found")
        party_name = None
        if bill.supplier_id:
            supplier = await self.supplier_repo.get_by_id(bill.supplier_id)
            party_name = supplier.name if supplier else None
        before = self._bill_snapshot(bill, party_name=party_name)
        saved = PharmacyPurchaseBillRead.model_validate(bill)
        bill.is_active = False
        await self.session.flush()
        await self._audit_bill(
            user, "DELETE", menu_code, "pharmacy_purchase_bill", bill, {"before": before}
        )
        return saved

    async def list_sale_bills(
        self,
        *,
        bill_kind: str = "sale",
        page: int = 1,
        page_size: int = 10,
        search: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        column_filters: dict[str, str] | None = None,
        sort: str = "bill_date",
        sort_dir: str = "desc",
    ) -> PaginatedResponse[PharmacyBillRegisterRow]:
        kind = (bill_kind or "sale").strip().lower()
        if kind not in {"sale", "return"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bill kind")
        rows, total = await self.sale_repo.list_paginated(
            bill_kind=kind,
            page=page,
            page_size=page_size,
            search=search,
            from_date=from_date,
            to_date=to_date,
            column_filters=column_filters,
            sort=sort,
            sort_dir=sort_dir,
        )
        items = [
            PharmacyBillRegisterRow(
                id=bill.id,
                bill_no=bill.bill_no,
                bill_date=bill.bill_date,
                party_name=bill.patient_name,
                item_count=item_count,
                gross_amount=bill.gross_amount,
                discount_amount=bill.discount_amount,
                net_amount=bill.net_amount,
                status=bill.status,
                bill_kind=bill.bill_kind,
            )
            for bill, item_count in rows
        ]
        pages = math.ceil(total / page_size) if page_size else 0
        return PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            pages=pages,
        )

    async def list_purchase_bills(
        self,
        *,
        bill_kind: str = "purchase",
        page: int = 1,
        page_size: int = 10,
        search: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        column_filters: dict[str, str] | None = None,
        sort: str = "bill_date",
        sort_dir: str = "desc",
    ) -> PaginatedResponse[PharmacyBillRegisterRow]:
        kind = (bill_kind or "purchase").strip().lower()
        if kind not in {"purchase", "return"}:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid bill kind")
        rows, total = await self.purchase_repo.list_paginated(
            bill_kind=kind,
            page=page,
            page_size=page_size,
            search=search,
            from_date=from_date,
            to_date=to_date,
            column_filters=column_filters,
            sort=sort,
            sort_dir=sort_dir,
        )
        items = [
            PharmacyBillRegisterRow(
                id=bill.id,
                bill_no=bill.bill_no,
                bill_date=bill.bill_date,
                party_name=supplier_name,
                invoice_no=bill.invoice_no,
                item_count=item_count,
                gross_amount=bill.gross_amount,
                discount_amount=bill.discount_amount,
                special_discount_amount=bill.special_discount_amount or 0,
                cash_discount_amount=bill.cash_discount_amount or 0,
                net_amount=bill.net_amount,
                status=bill.status,
                bill_kind=bill.bill_kind,
            )
            for bill, item_count, supplier_name in rows
        ]
        pages = math.ceil(total / page_size) if page_size else 0
        return PaginatedResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            pages=pages,
        )

    async def sales_register(self, from_date: date, to_date: date) -> list[PharmacySalesRegisterRow]:
        bills = await self.sale_repo.list_by_date_range(from_date, to_date)
        return [
            PharmacySalesRegisterRow(
                bill_no=bill.bill_no,
                bill_date=bill.bill_date,
                patient_name=bill.patient_name,
                item_count=len(bill.lines),
                gross_amount=bill.gross_amount,
                discount_amount=bill.discount_amount,
                net_amount=bill.net_amount,
            )
            for bill in bills
        ]

    async def sales_summary(self, from_date: date, to_date: date) -> list[PharmacySalesSummaryRow]:
        rows = await sales_summary_by_item(self.session, from_date, to_date)
        return [
            PharmacySalesSummaryRow(
                item_code=row[0],
                item_name=row[1],
                total_qty=int(row[2]),
                total_amount=Decimal(str(row[3])),
            )
            for row in rows
        ]

    async def schedule_h_report(self, from_date: date, to_date: date) -> list[PharmacyScheduleHRow]:
        rows = await schedule_h_sales(self.session, from_date, to_date)
        return [
            PharmacyScheduleHRow(
                bill_no=row[0],
                bill_date=row[1],
                patient_name=row[2],
                item_code=row[3],
                item_name=row[4],
                schedule=row[5] or "",
                quantity=int(row[6]),
                amount=Decimal(str(row[7])),
            )
            for row in rows
        ]

    async def consolidated_stock_report(self) -> list[PharmacyStockRow]:
        purchased = await purchased_qty_by_item(self.session)
        sold = await sold_qty_by_item(self.session)
        items = await list_active_items(self.session)
        rows: list[PharmacyStockRow] = []
        for item in items:
            purchased_qty = purchased.get(item.id, 0)
            sold_qty = sold.get(item.id, 0)
            rows.append(
                PharmacyStockRow(
                    item_type=item.item_type,
                    item_code=item.code,
                    item_name=item.name,
                    unit=item.unit,
                    purchased_qty=purchased_qty,
                    sold_qty=sold_qty,
                    balance_qty=purchased_qty - sold_qty,
                    reorder_level=item.reorder_level,
                )
            )
        return rows

    @staticmethod
    def _bill_totals(lines_data, data, *, sale_rounding: bool):
        gross = sum(line["line_net"] for line in lines_data)
        discount = Decimal(str(data.discount_amount or 0))
        subtotal = gross - discount
        if subtotal < 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Net amount cannot be negative")
        if sale_rounding:
            rounded_net = subtotal.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            round_off = Decimal(
                str(data.round_off if data.round_off is not None else rounded_net - subtotal)
            )
        else:
            round_off = Decimal(str(data.round_off or 0))
        return gross, discount, round_off, subtotal + round_off

    async def _check_returnable_sale(self, lines_data, own_bill=None) -> None:
        requested: dict[tuple[str, str], int] = {}
        returnable: dict[tuple[str, str], int] = {}
        for line in lines_data:
            item = line["item"]
            batch = (line.get("batch_no") or "").strip()
            requested[(item.id, batch)] = requested.get((item.id, batch), 0) + int(line["quantity"])
            if not any(existing[0] == item.id for existing in returnable):
                for row in await returnable_sale_batches_for_item(self.session, item.id):
                    returnable[(item.id, (row.get("batch_no") or "").strip())] = int(
                        row.get("stock_qty") or 0
                    )
        if own_bill is not None:
            for old_line in own_bill.lines:
                key = (old_line.item_id, (old_line.batch_no or "").strip())
                returnable[key] = returnable.get(key, 0) + int(old_line.quantity)
        for key, quantity in requested.items():
            available = returnable.get(key, 0)
            if quantity > available:
                item = next(line["item"] for line in lines_data if line["item"].id == key[0])
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Only {available} of {item.code} batch {key[1] or 'unbatched'} "
                        f"is available to return"
                    ),
                )

    async def _check_purchase_return(self, lines_data, own_bill=None) -> None:
        requested: dict[str, int] = {}
        for line in lines_data:
            requested[line["item"].id] = requested.get(line["item"].id, 0) + int(line["quantity"])
        purchased = await purchased_qty_by_item(self.session)
        sold = await sold_qty_by_item(self.session)
        own_qty: dict[str, int] = {}
        if own_bill is not None:
            for old_line in own_bill.lines:
                own_qty[old_line.item_id] = own_qty.get(old_line.item_id, 0) + int(old_line.quantity)
        for item_id, qty in requested.items():
            item = next(line["item"] for line in lines_data if line["item"].id == item_id)
            stock = purchased.get(item.id, 0) - sold.get(item.id, 0) + own_qty.get(item.id, 0)
            if qty > stock:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient stock for {item.code} (available {stock}, return {qty})",
                )

    @staticmethod
    def _bill_snapshot(bill, *, party_name: str | None = None) -> dict:
        return {
            "bill_no": bill.bill_no,
            "bill_date": bill.bill_date.isoformat() if bill.bill_date else None,
            "bill_kind": bill.bill_kind,
            "party_name": party_name or getattr(bill, "patient_name", None),
            "invoice_no": getattr(bill, "invoice_no", None),
            "gross_amount": str(bill.gross_amount),
            "discount_amount": str(bill.discount_amount),
            "net_amount": str(bill.net_amount),
            "remarks": bill.remarks,
            "lines": [
                {
                    "item_code": line.item_code,
                    "item_name": line.item_name,
                    "batch_no": line.batch_no,
                    "expiry_date": line.expiry_date.isoformat() if line.expiry_date else None,
                    "quantity": line.quantity,
                    "rate": str(line.rate),
                    "line_net": str(line.line_net),
                }
                for line in sorted(bill.lines, key=lambda l: l.sort_order or 0)
            ],
        }

    async def _audit_bill(self, user, action, menu_code, entity_type, bill, details) -> None:
        label = menu_label(menu_code) or entity_type.replace("_", " ").title()
        await record_audit(
            self.session,
            user=user,
            action=action,
            menu_code=menu_code,
            entity_type=entity_type,
            entity_id=bill.id,
            ref_no=bill.bill_no,
            summary=(
                f"{action.title()} {label} {bill.bill_no} · net {bill.net_amount} "
                f"· {len(details.get('after', {}).get('lines') or details.get('before', {}).get('lines') or [])} line(s)"
            ),
            details=details,
        )

    @staticmethod
    def _positive_factor(value) -> Decimal:
        try:
            factor = Decimal(str(value if value is not None else 0))
        except Exception:
            factor = Decimal("0")
        return factor if factor > 0 else Decimal("0")

    @classmethod
    def _pack_factor(cls, item, line_factor) -> Decimal:
        sent = cls._positive_factor(line_factor)
        if sent > 0:
            return sent
        master = cls._positive_factor(getattr(item, "factor", None))
        return master if master > 0 else Decimal("1")

    @staticmethod
    def _unit_mrp(pack_mrp, factor: Decimal) -> Decimal:
        """Purchase MRP is the pack price; each tablet MRP is pack MRP / factor."""
        pack = Decimal(str(pack_mrp or 0))
        divisor = factor if factor > 0 else Decimal("1")
        return (pack / divisor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _tablet_qty(number: int, factor: Decimal) -> int:
        tablets = (Decimal(number) * factor).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return max(1, int(tablets))

    @classmethod
    def _purchase_packs(cls, line, factor: Decimal) -> tuple[int, int]:
        nos = max(1, int(line.nos or 1))
        qty = max(1, int(line.quantity or 1))
        tablets_from_nos = cls._tablet_qty(nos, factor)
        if qty == tablets_from_nos or nos > 1:
            return nos, tablets_from_nos if qty != tablets_from_nos else qty
        number = qty
        return number, cls._tablet_qty(number, factor)

    async def _resolve_sale_lines(
        self,
        lines,
        *,
        default_rate_field: str = "sale_rate",
        purchase_discounts: bool = False,
        pack_pricing: bool = False,
    ) -> list[dict]:
        resolved: list[dict] = []
        for line in lines:
            item = await self.item_repo.get_by_id(line.item_id)
            if not item or not item.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid pharmacy item: {line.item_id}",
                )
            default_rate = getattr(item, default_rate_field) or Decimal("0")
            entered_rate = Decimal(str(line.rate if line.rate is not None else default_rate))
            entered_mrp = Decimal(str(line.mrp if line.mrp is not None else 0))
            if pack_pricing:
                factor = self._pack_factor(item, line.factor)
                nos, qty = self._purchase_packs(line, factor)
                rate = (entered_rate / factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                amount = (Decimal(nos) * entered_rate).quantize(Decimal("0.01"))
                mrp = entered_mrp
            else:
                qty = line.quantity
                nos = 1
                factor = self._positive_factor(getattr(item, "factor", None)) or Decimal("1")
                mrp = entered_mrp if entered_mrp > 0 else entered_rate
                rate = mrp
                amount = (Decimal(qty) * mrp).quantize(Decimal("0.01"))
            tax_percent = Decimal(str(line.tax_percent or 0))
            tax_amount = (
                Decimal(str(line.tax_amount))
                if line.tax_amount is not None
                else (amount * tax_percent / Decimal("100")).quantize(Decimal("0.01"))
            )
            dis_percent = Decimal(str(line.line_discount_percent or 0))
            dis_amount = (
                Decimal(str(line.line_discount_amount))
                if line.line_discount_amount is not None
                else (amount * dis_percent / Decimal("100")).quantize(Decimal("0.01"))
            )
            special_percent = Decimal(str(line.special_discount_percent or 0)) if purchase_discounts else Decimal("0")
            cash_percent = Decimal(str(line.cash_discount_percent or 0)) if purchase_discounts else Decimal("0")
            special_amount = (amount * special_percent / Decimal("100")).quantize(Decimal("0.01"))
            cash_amount = (amount * cash_percent / Decimal("100")).quantize(Decimal("0.01"))
            line_net = (
                Decimal(str(line.line_net))
                if line.line_net is not None
                else (amount + tax_amount - dis_amount - special_amount - cash_amount).quantize(Decimal("0.01"))
            )
            if line_net < 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Discounts on {item.code} are more than the line amount",
                )
            resolved.append(
                {
                    "item": item,
                    "mrp": mrp,
                    "rate": rate,
                    "quantity": qty,
                    "nos": nos,
                    "factor": factor,
                    "amount": amount,
                    "tax_percent": tax_percent,
                    "tax_amount": tax_amount,
                    "line_discount_percent": dis_percent,
                    "line_discount_amount": dis_amount,
                    "special_discount_percent": special_percent,
                    "special_discount_amount": special_amount,
                    "cash_discount_percent": cash_percent,
                    "cash_discount_amount": cash_amount,
                    "line_net": line_net,
                    "batch_no": line.batch_no,
                    "expiry_date": line.expiry_date,
                    "user1": (line.user1 or "").strip() or None,
                }
            )
        return resolved

    async def _resolve_lines(self, lines, *, default_rate_field: str) -> list[dict]:
        resolved: list[dict] = []
        for line in lines:
            item = await self.item_repo.get_by_id(line.item_id)
            if not item or not item.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid pharmacy item: {line.item_id}",
                )
            default_rate = getattr(item, default_rate_field) or Decimal("0")
            rate = Decimal(str(line.rate if line.rate is not None else default_rate))
            amount = rate * line.quantity
            resolved.append(
                {
                    "item": item,
                    "rate": rate,
                    "quantity": line.quantity,
                    "amount": amount,
                    "batch_no": line.batch_no,
                    "expiry_date": line.expiry_date,
                }
            )
        return resolved
