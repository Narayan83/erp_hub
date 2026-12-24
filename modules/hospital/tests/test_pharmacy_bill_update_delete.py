"""Pharmacy bill edit/delete from registers: update keeps bill_no, delete is soft, both audit-logged."""

import asyncio
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

import modules.hospital.hms.services.pharmacy_bills as bills_module
from modules.hospital.hms.models.audit_log import HmsAuditLog
from modules.hospital.hms.schemas.pharmacy import (
    PharmacyBillLineCreate,
    PharmacyPurchaseBillCreate,
    PharmacySaleBillCreate,
)
from modules.hospital.hms.services.pharmacy_bills import PharmacyBillService

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def _now_line(**over):
    base = dict(
        id="line-1",
        item_id="i1",
        item_code="PCM",
        item_name="Paracetamol",
        unit="STRIP",
        schedule=None,
        nos=1,
        factor=Decimal("1"),
        batch_no="B1",
        expiry_date=date(2027, 3, 31),
        mrp=Decimal("12"),
        rate=Decimal("10"),
        quantity=2,
        tax_percent=Decimal("0"),
        tax_amount=Decimal("0"),
        amount=Decimal("20"),
        line_discount_percent=Decimal("0"),
        line_discount_amount=Decimal("0"),
        line_net=Decimal("20"),
        user1=None,
        sort_order=0,
    )
    base.update(over)
    return SimpleNamespace(**base)


def _sale_bill(**over):
    base = dict(
        id="bill-1",
        bill_no="SB1",
        bill_date=date(2026, 12, 10),
        patient_id=None,
        patient_name="Walk-in",
        doctor_id=None,
        doctor_name=None,
        scheme=None,
        payment_mode_id=None,
        is_cash=True,
        gross_amount=Decimal("20"),
        discount_amount=Decimal("0"),
        round_off=Decimal("0"),
        net_amount=Decimal("20"),
        address1=None,
        address2=None,
        address3=None,
        remarks=None,
        status="saved",
        bill_kind="sale",
        is_active=True,
        lines=[_now_line()],
        created_at=NOW,
        updated_at=NOW,
    )
    base.update(over)
    return SimpleNamespace(**base)


class _FakeSession:
    def __init__(self, bill):
        self.bill = bill
        self.added = []

    def add(self, obj):
        self.added.append(obj)
        if getattr(obj, "bill_id", None) == self.bill.id and hasattr(obj, "item_code"):
            self.bill.lines.append(obj)

    async def delete(self, obj):
        if obj in self.bill.lines:
            self.bill.lines.remove(obj)

    async def flush(self):
        for index, obj in enumerate(self.added, start=1):
            if getattr(obj, "id", None) in (None, ""):
                obj.id = f"new-{index}"

    async def get(self, model, key):
        return None


class _FakeRepo:
    def __init__(self, bill):
        self.bill = bill

    async def get_with_lines(self, bill_id):
        return self.bill if bill_id == self.bill.id else None


class _ItemRepo:
    async def get_by_id(self, item_id):
        return SimpleNamespace(
            id=item_id, code="PCM", name="Paracetamol", unit="STRIP", schedule=None,
            is_active=True, purchase_rate=Decimal("8"), sale_rate=Decimal("10"), mrp=Decimal("12"),
        )


def _service(bill):
    service = PharmacyBillService.__new__(PharmacyBillService)
    service.session = _FakeSession(bill)
    service.sale_repo = _FakeRepo(bill)
    service.purchase_repo = _FakeRepo(bill)
    service.item_repo = _ItemRepo()
    service.supplier_repo = SimpleNamespace(get_by_id=lambda _id: None)
    return service


def _audits(service):
    return [o for o in service.session.added if isinstance(o, HmsAuditLog)]


def _user():
    return SimpleNamespace(id="u1", full_name="Admin", username="admin", email="a@x.in")


def test_update_sale_bill_keeps_bill_no_recomputes_net_and_audits():
    bill = _sale_bill()
    service = _service(bill)
    data = PharmacySaleBillCreate(
        patient_name="Walk-in",
        bill_date=date(2026, 12, 10),
        is_cash=True,
        lines=[PharmacyBillLineCreate(item_id="i1", quantity=3, mrp=Decimal("10"), rate=Decimal("10"), batch_no="B1")],
    )
    result = asyncio.run(service.update_sale_bill("bill-1", data, _user(), "sales_register"))

    assert result.bill_no == "SB1"
    assert result.net_amount == Decimal("30.00")
    assert bill.is_active is True
    audits = _audits(service)
    assert len(audits) == 1
    audit = audits[0]
    assert audit.action == "UPDATE"
    assert audit.entity_type == "pharmacy_sale_bill"
    assert audit.entity_id == "bill-1"
    assert audit.ref_no == "SB1"
    assert audit.menu_code == "sales_register"
    assert audit.user_id == "u1"
    assert audit.details["before"]["lines"][0]["quantity"] == 2
    assert audit.details["after"]["lines"][0]["quantity"] == 3
    assert audit.details["after"]["net_amount"] == "30.00"


def test_delete_sale_bill_soft_deletes_and_audits():
    bill = _sale_bill()
    service = _service(bill)
    result = asyncio.run(service.delete_sale_bill("bill-1", _user(), "sales_register"))

    assert result.bill_no == "SB1"
    assert bill.is_active is False
    audits = _audits(service)
    assert len(audits) == 1
    assert audits[0].action == "DELETE"
    assert audits[0].details["before"]["bill_no"] == "SB1"
    assert audits[0].details["before"]["lines"][0]["item_code"] == "PCM"


def test_delete_missing_sale_bill_404():
    service = _service(_sale_bill())
    with pytest.raises(HTTPException) as exc:
        asyncio.run(service.delete_sale_bill("nope", _user(), "sales_register"))
    assert exc.value.status_code == 404


def test_purchase_return_update_validates_against_stock_plus_own_qty(monkeypatch):
    async def fake_purchased(_session):
        return {"i1": 10}

    async def fake_sold(_session):
        return {"i1": 7}  # current stock 3

    monkeypatch.setattr(bills_module, "purchased_qty_by_item", fake_purchased)
    monkeypatch.setattr(bills_module, "sold_qty_by_item", fake_sold)

    item = SimpleNamespace(id="i1", code="PCM")
    lines_data = [{"item": item, "quantity": 5}]
    own_bill = SimpleNamespace(lines=[_now_line(quantity=2)])

    service = _service(_sale_bill())
    # Return of 5 exceeds current stock 3 on create...
    with pytest.raises(HTTPException):
        asyncio.run(service._check_purchase_return(lines_data))
    # ...but editing the existing return of 2 may keep/grow to 3 + 2 = 5.
    asyncio.run(service._check_purchase_return(lines_data, own_bill=own_bill))


def test_sale_return_update_validates_against_returnable_plus_own_qty(monkeypatch):
    async def fake_returnable(_session, _item_id):
        return [{"batch_no": "B1", "stock_qty": 1}]

    monkeypatch.setattr(bills_module, "returnable_sale_batches_for_item", fake_returnable)

    item = SimpleNamespace(id="i1", code="PCM")
    lines_data = [{"item": item, "quantity": 3, "batch_no": "B1"}]
    own_bill = SimpleNamespace(lines=[_now_line(quantity=2)])
    service = _service(_sale_bill(bill_kind="return"))

    with pytest.raises(HTTPException):
        asyncio.run(service._check_returnable_sale(lines_data))
    asyncio.run(service._check_returnable_sale(lines_data, own_bill=own_bill))


def test_update_purchase_bill_keeps_bill_no_and_audits(monkeypatch):
    async def no_supplier(_id):
        return None

    bill = _sale_bill(
        bill_no="PB1",
        patient_name=None,
        supplier_id=None,
        invoice_no="INV1",
        lines=[_now_line()],
    )
    service = _service(bill)
    service.supplier_repo = SimpleNamespace(get_by_id=no_supplier)
    data = PharmacyPurchaseBillCreate(
        invoice_no="INV2",
        lines=[
            PharmacyBillLineCreate(
                item_id="i1", quantity=4, rate=Decimal("8"), batch_no="B9",
                special_discount_percent=Decimal("10"),
            )
        ],
    )
    result = asyncio.run(service.update_purchase_bill("bill-1", data, _user(), "purchase_register"))

    assert result.bill_no == "PB1"
    assert result.invoice_no == "INV2"
    assert result.net_amount == Decimal("28.80")
    audits = _audits(service)
    assert len(audits) == 1
    assert audits[0].action == "UPDATE"
    assert audits[0].entity_type == "pharmacy_purchase_bill"
    assert audits[0].details["after"]["invoice_no"] == "INV2"
