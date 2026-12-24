"""Medicine bills: batch / expiry print columns and purchase special / cash discount."""

import asyncio
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from erp_core.printing.layouts import normalize_layout
from erp_core.printing.renderer import render_bill_html
from modules.hospital.hms.reports.bill_context import (
    build_pharmacy_purchase_bill_context,
    build_pharmacy_sale_bill_context,
)
from modules.hospital.hms.schemas.pharmacy import PharmacyBillLineCreate
from modules.hospital.hms.services.pharmacy_bills import PharmacyBillService


def _field_ids(code: str, band: str) -> set[str]:
    layout = normalize_layout(code, None)
    return {field["id"] for field in layout["formats"]["A4"][band]}


def test_medicine_bills_offer_batch_and_expiry_columns():
    for code in ("PHARMACY_SALE_BILL", "PHARMACY_PURCHASE_BILL"):
        assert {"batch_no", "expiry_date", "disc_percent", "tax_percent"} <= _field_ids(code, "columns")


def test_special_and_cash_discount_are_purchase_only():
    purchase_columns = _field_ids("PHARMACY_PURCHASE_BILL", "columns")
    assert {"special_disc_percent", "cash_disc_amount"} <= purchase_columns
    assert {"special_discount_total", "cash_discount_total"} <= _field_ids("PHARMACY_PURCHASE_BILL", "totals")
    assert "special_disc_percent" not in _field_ids("PHARMACY_SALE_BILL", "columns")
    assert "batch_no" not in _field_ids("OPD_BILL", "columns")


def test_designed_layout_keeps_new_columns_available():
    layout = normalize_layout(
        "PHARMACY_SALE_BILL",
        {"designed": True, "formats": {"A4": {"columns": [{"id": "name", "visible": True}]}}},
    )
    columns = {field["id"]: field for field in layout["formats"]["A4"]["columns"]}
    assert columns["batch_no"]["visible"] is False
    assert columns["expiry_date"]["visible"] is False


def test_purchase_bill_prints_batch_expiry_and_discounts():
    line = SimpleNamespace(
        item_code="PCM",
        item_name="Paracetamol",
        unit="STRIP",
        schedule=None,
        batch_no="B42",
        expiry_date=date(2027, 3, 31),
        rate=Decimal("10"),
        quantity=10,
        amount=Decimal("100"),
        line_discount_percent=Decimal("5"),
        line_discount_amount=Decimal("5"),
        special_discount_percent=Decimal("2"),
        special_discount_amount=Decimal("2"),
        cash_discount_percent=Decimal("1"),
        cash_discount_amount=Decimal("1"),
        tax_percent=Decimal("0"),
        tax_amount=Decimal("0"),
        line_net=Decimal("92"),
        is_active=True,
    )
    bill = SimpleNamespace(
        bill_no="PB1",
        bill_date=date(2026, 12, 11),
        bill_kind="purchase",
        invoice_no="INV1",
        discount_amount=Decimal("0"),
        special_discount_amount=Decimal("2"),
        cash_discount_amount=Decimal("1"),
        gross_amount=Decimal("92"),
        net_amount=Decimal("92"),
        remarks=None,
        lines=[line],
    )
    ctx = build_pharmacy_purchase_bill_context(bill, supplier_name="ABC Pharma")
    row = ctx["lines"][0]
    assert row["batch_no"] == "B42"
    assert row["expiry_date"] == "31/03/2027"
    assert row["qty"] == 10
    assert row["rate"] == "10.00"
    assert row["special_disc_amount"] == "2.00"
    assert row["cash_disc_percent"] == "1.00"
    assert ctx["special_discount_total"] == "2.00"
    assert ctx["cash_discount_total"] == "1.00"

    layout = normalize_layout(
        "PHARMACY_PURCHASE_BILL",
        {
            "designed": True,
            "formats": {
                "A4": {
                    "columns": [
                        {"id": "name", "visible": True},
                        {"id": "batch_no", "visible": True},
                        {"id": "expiry_date", "visible": True},
                        {"id": "cash_disc_amount", "visible": True},
                    ],
                    "totals": [{"id": "special_discount_total", "visible": True}],
                }
            },
        },
    )
    html = render_bill_html(ctx, layout, "A4")
    assert "B42" in html
    assert "31/03/2027" in html
    assert "Cash disc amt" in html
    assert "Special discount" in html


def test_purchase_bill_prints_pack_number_and_pack_rate():
    line = SimpleNamespace(
        item_code="PCM",
        item_name="Paracetamol",
        unit="STRIP",
        schedule=None,
        batch_no="B42",
        expiry_date=date(2027, 3, 31),
        nos=5,
        factor=Decimal("10"),
        rate=Decimal("10"),
        quantity=50,
        amount=Decimal("500"),
        line_discount_percent=Decimal("0"),
        line_discount_amount=Decimal("0"),
        special_discount_percent=Decimal("0"),
        special_discount_amount=Decimal("0"),
        cash_discount_percent=Decimal("0"),
        cash_discount_amount=Decimal("0"),
        tax_percent=Decimal("0"),
        tax_amount=Decimal("0"),
        line_net=Decimal("500"),
        is_active=True,
    )
    bill = SimpleNamespace(
        bill_no="PB2",
        bill_date=date(2026, 12, 20),
        bill_kind="purchase",
        invoice_no="INV2",
        discount_amount=Decimal("0"),
        special_discount_amount=Decimal("0"),
        cash_discount_amount=Decimal("0"),
        gross_amount=Decimal("500"),
        net_amount=Decimal("500"),
        remarks=None,
        lines=[line],
    )
    row = build_pharmacy_purchase_bill_context(bill, supplier_name="ABC Pharma")["lines"][0]
    assert row["qty"] == 5
    assert row["rate"] == "100.00"
    assert row["amount"] == "500.00"


class _ItemRepo:
    async def get_by_id(self, item_id):
        return SimpleNamespace(
            id=item_id, code="PCM", is_active=True, purchase_rate=Decimal("10"), sale_rate=None, mrp=None
        )


def _resolve(*, purchase_discounts: bool):
    service = PharmacyBillService.__new__(PharmacyBillService)
    service.item_repo = _ItemRepo()
    line = PharmacyBillLineCreate(
        item_id="i1",
        quantity=10,
        mrp=Decimal("10"),
        rate=Decimal("10"),
        line_discount_percent=Decimal("5"),
        special_discount_percent=Decimal("2"),
        cash_discount_percent=Decimal("1"),
    )
    return asyncio.run(
        service._resolve_sale_lines(
            [line],
            default_rate_field="purchase_rate",
            purchase_discounts=purchase_discounts,
            pack_pricing=purchase_discounts,
        )
    )[0]


def test_purchase_line_net_subtracts_special_and_cash_discount():
    line = _resolve(purchase_discounts=True)
    assert line["special_discount_amount"] == Decimal("2.00")
    assert line["cash_discount_amount"] == Decimal("1.00")
    assert line["line_net"] == Decimal("92.00")


def test_sale_line_ignores_purchase_discounts():
    line = _resolve(purchase_discounts=False)
    assert line["special_discount_amount"] == Decimal("0.00")
    assert line["line_net"] == Decimal("95.00")


class _FactorItemRepo:
    async def get_by_id(self, item_id):
        return SimpleNamespace(
            id=item_id,
            code="PCM",
            is_active=True,
            factor=Decimal("10"),
            purchase_rate=Decimal("10"),
            sale_rate=None,
            mrp=None,
        )


def test_purchase_number_uses_master_factor_and_keeps_pack_amount():
    service = PharmacyBillService.__new__(PharmacyBillService)
    service.item_repo = _FactorItemRepo()
    line = PharmacyBillLineCreate(
        item_id="i1",
        nos=5,
        factor=Decimal("10"),
        quantity=50,
        rate=Decimal("100"),
        mrp=Decimal("100"),
    )
    resolved = asyncio.run(
        service._resolve_sale_lines([line], default_rate_field="purchase_rate", purchase_discounts=True, pack_pricing=True)
    )[0]
    assert resolved["nos"] == 5
    assert resolved["factor"] == Decimal("10")
    assert resolved["quantity"] == 50
    assert resolved["rate"] == Decimal("10.00")
    assert resolved["mrp"] == Decimal("100")
    assert resolved["amount"] == Decimal("500.00")
    assert PharmacyBillService._unit_mrp(resolved["mrp"], resolved["factor"]) == Decimal("10.00")


def test_purchase_without_factor_defaults_to_one():
    service = PharmacyBillService.__new__(PharmacyBillService)
    service.item_repo = _ItemRepo()
    line = PharmacyBillLineCreate(item_id="i1", nos=5, quantity=5, rate=Decimal("100"))
    resolved = asyncio.run(
        service._resolve_sale_lines([line], default_rate_field="purchase_rate", purchase_discounts=True, pack_pricing=True)
    )[0]
    assert resolved["factor"] == Decimal("1")
    assert resolved["quantity"] == 5
    assert resolved["rate"] == Decimal("100.00")
    assert resolved["amount"] == Decimal("500.00")


def test_sale_qty_uses_tablet_mrp():
    service = PharmacyBillService.__new__(PharmacyBillService)
    service.item_repo = _FactorItemRepo()
    line = PharmacyBillLineCreate(item_id="i1", quantity=5, mrp=Decimal("10"), rate=Decimal("99"))
    resolved = asyncio.run(service._resolve_sale_lines([line]))[0]
    assert resolved["quantity"] == 5
    assert resolved["mrp"] == Decimal("10")
    assert resolved["rate"] == Decimal("10")
    assert resolved["amount"] == Decimal("50.00")


def test_purchase_pack_mrp_converts_to_tablet_mrp():
    assert PharmacyBillService._unit_mrp(Decimal("100"), Decimal("10")) == Decimal("10.00")
    assert PharmacyBillService._unit_mrp(Decimal("100"), Decimal("1")) == Decimal("100.00")


def test_sale_bill_prints_tablet_mrp():
    line = SimpleNamespace(
        item_code="PCM",
        item_name="Paracetamol",
        unit="TAB",
        schedule=None,
        batch_no="B42",
        expiry_date=date(2027, 3, 31),
        mrp=Decimal("10"),
        rate=Decimal("10"),
        quantity=5,
        amount=Decimal("50"),
        line_discount_percent=Decimal("0"),
        line_discount_amount=Decimal("0"),
        tax_percent=Decimal("0"),
        tax_amount=Decimal("0"),
        line_net=Decimal("50"),
        is_active=True,
    )
    bill = SimpleNamespace(
        bill_no="SB1",
        bill_date=date(2026, 12, 23),
        bill_kind="sale",
        patient_name="Walk-in",
        doctor_name=None,
        is_cash=True,
        scheme=None,
        discount_amount=Decimal("0"),
        gross_amount=Decimal("50"),
        net_amount=Decimal("50"),
        remarks=None,
        lines=[line],
    )
    row = build_pharmacy_sale_bill_context(bill)["lines"][0]
    assert row["mrp"] == "10.00"
    assert row["qty"] == 5
    assert row["amount"] == "50.00"
    layout = normalize_layout("PHARMACY_SALE_BILL", None)
    visible = [field["id"] for field in layout["formats"]["A4"]["columns"] if field.get("visible")]
    assert "mrp" in visible
    assert "rate" not in visible
