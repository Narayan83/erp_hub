import asyncio
from datetime import date

from erp_core.printing.layouts import default_document_layout
from erp_core.printing.renderer import render_document_html
from erp_core.services.print_configs import PrintConfigService
from modules.hospital.hms.reports.bill_context import build_pathology_report_context


def test_pathology_report_is_listed_for_hospital_template_design():
    async def no_menus():
        return []

    hospital_service = PrintConfigService(session=None, product="hospital")
    hospital_service.active_product_menus = no_menus
    hospital_docs = asyncio.run(hospital_service.product_documents())
    assert any(
        doc["code"] == "PATHOLOGY_REPORT" and doc["name"] == "Pathology Lab Report"
        for doc in hospital_docs
    )
    assert asyncio.run(hospital_service.resolve_document("PATHOLOGY_REPORT")) == (
        "PATHOLOGY_REPORT",
        "Pathology Lab Report",
    )

    other_service = PrintConfigService(session=None, product="generp")
    other_service.active_product_menus = no_menus
    other_docs = asyncio.run(other_service.product_documents())
    assert all(doc["code"] != "PATHOLOGY_REPORT" for doc in other_docs)


def test_designed_pathology_report_includes_saved_results_and_report_fields():
    bill = {
        "bill_no": "PTH202612040001",
        "bill_date": date(2026, 12, 4),
        "patient_no": "P20261204001",
        "patient_name": "Alba Fernandes",
        "patient_gender": "F",
        "patient_age": "36 Y",
        "doctor_name": "Dr. Pathologist",
        "referring_doctor": "Dr. Referrer",
        "lines": [
            {
                "id": "line-1",
                "service_id": "cbc",
                "service_code": "CBC",
                "service_name": "Complete Blood Count",
                "panel_name": "Complete Blood Count",
                "is_panel_parent": True,
                "sort_order": 0,
                "rate": 150,
                "amount": 150,
            }
        ],
    }
    order = {
        "sample_no": "S-20261204001",
        "sample_date": date(2026, 12, 4),
        "status": "billed",
        "results": [
            {
                "bill_line_id": "line-1",
                "panel_service_id": "cbc",
                "panel_group_order": 0,
                "bill_line_sort_order": 0,
                "sort_order": 0,
                "parameter_name": "Haemoglobin",
                "parameter_code": "HB",
                "service_name": "Complete Blood Count",
                "result_value": "12.2",
                "unit_name": "g/dL",
                "reference_range_text": "11.5-16.0 g/dL",
                "is_abnormal": False,
            }
        ],
    }

    context = build_pathology_report_context(bill, order)
    layout = default_document_layout("PATHOLOGY_REPORT")
    layout["designed"] = True
    html = render_document_html(
        code="PATHOLOGY_REPORT",
        context=context,
        layout_raw=layout,
        bill_format="A4",
    )

    assert "PTH202612040001" in html
    assert "Complete Blood Count" in html
    assert "Haemoglobin" in html
    assert "12.2" in html
    assert "g/dL" in html
    assert "11.5-16.0 g/dL" in html
    assert "Dr. Pathologist" in html
