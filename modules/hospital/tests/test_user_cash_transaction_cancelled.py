from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.reports.user_cash_transaction_context import (
    build_user_cash_transaction_report_context,
)
from modules.hospital.hms.services.user_cash_transaction_report import (
    UserCashTransactionReportService,
    _CashRow,
)


def test_cancelled_bill_is_visible_but_excluded_from_report_totals():
    service = object.__new__(UserCashTransactionReportService)
    cancelled = _CashRow(
        section="OPD",
        user_id="user-1",
        doc_no="OPD-100",
        patient_no="P-100",
        patient_name="Patient One",
        payment_mode_id="cash",
        payment_mode_name="Cash",
        amount=Decimal("125.00"),
        entry_date=date(2026, 12, 4),
        is_cancelled=True,
    )
    report = service._build_detail(
        [cancelled],
        name_map={"user-1": "User One"},
        display_name="User One",
        single_user_id="user-1",
        from_date=cancelled.entry_date,
        to_date=cancelled.entry_date,
        mode_label="Cash",
    )

    opd = next(group for group in report.bill_type_groups if group.bill_type == "OPD")
    row = opd.payment_groups[0].rows[0]
    assert row.is_cancelled is True
    assert row.amount == Decimal("125.00")
    assert opd.payment_groups[0].subtotal == Decimal("0")
    assert report.bill_collection_total == Decimal("0")
    assert report.overall_grand_total == Decimal("0")
    row_context = build_user_cash_transaction_report_context(report)["bill_type_groups"][0][
        "payment_groups"
    ][0]["rows"][0]
    assert row_context["is_cancelled"] is True
    assert row_context["amount"] == "125.00"

    day_report = service._build_day_wise(
        [cancelled],
        name_map={"user-1": "User One"},
        display_name="User One",
        single_user_id="user-1",
        from_date=cancelled.entry_date,
        to_date=cancelled.entry_date,
        mode_label="Cash",
    )
    assert day_report.day_groups[0].day_total == Decimal("0")
    assert day_report.overall_grand_total == Decimal("0")
