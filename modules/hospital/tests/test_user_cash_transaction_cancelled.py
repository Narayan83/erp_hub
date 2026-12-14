import asyncio
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.services.user_cash_transaction_report import (
    UserCashTransactionReportService,
    _CashRow,
)


def _row(doc_no: str, amount: str, *, is_cancelled: bool) -> _CashRow:
    return _CashRow(
        section="OPD",
        user_id="user-1",
        doc_no=doc_no,
        patient_no="P-100",
        patient_name="Patient One",
        payment_mode_id="cash",
        payment_mode_name="Cash",
        amount=Decimal(amount),
        entry_date=date(2026, 12, 4),
        is_cancelled=is_cancelled,
    )


def _service(rows: list[_CashRow]) -> UserCashTransactionReportService:
    service = object.__new__(UserCashTransactionReportService)

    async def resolve_users(_user_id):
        return ["user-1"], "User One", {"user-1": "User One"}

    async def resolve_mode(_mode_id):
        return None, "All Modes"

    async def fetch_rows(*_args):
        return list(rows)

    async def fetch_none(*_args):
        return []

    service._resolve_users = resolve_users
    service._resolve_payment_mode = resolve_mode
    service._fetch_opd_rows = fetch_rows
    service._fetch_ipd_rows = fetch_none
    service._fetch_pathology_rows = fetch_none
    service._fetch_single_service_rows = fetch_none
    service._fetch_voucher_rows = fetch_none
    return service


def test_cancelled_bills_are_removed_from_report():
    service = _service(
        [_row("OPD-100", "125.00", is_cancelled=True), _row("OPD-101", "50.00", is_cancelled=False)]
    )

    report = asyncio.run(service.build_report(user_id="user-1", report_type="detail"))
    opd = next(group for group in report.bill_type_groups if group.bill_type == "OPD")
    bill_nos = [row.bill_no for group in opd.payment_groups for row in group.rows]
    assert bill_nos == ["OPD-101"]
    assert report.bill_collection_total == Decimal("50.00")
    assert report.overall_grand_total == Decimal("50.00")

    day_report = asyncio.run(service.build_report(user_id="user-1", report_type="day_wise"))
    assert day_report.day_groups[0].day_total == Decimal("50.00")
    assert day_report.overall_grand_total == Decimal("50.00")
