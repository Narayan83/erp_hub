from datetime import date, datetime, timezone
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.menus import HOSPITAL_MENUS
from modules.hospital.hms.models.patient_document import PatientDocument
from modules.hospital.hms.schema_columns import _PATIENT_DOCUMENT_SQL
from modules.hospital.hms.seeds.menu_definitions import (
    DOCTOR_DESK_ROLE_GRANTS,
    HOSPITAL_ONLY_MENUS,
    MENU_DEFINITIONS,
)
from modules.hospital.hms.services.doctor_desk import desk_sort_key
from modules.hospital.hms.services.doctor_scope import DOCTOR_NOT_LINKED, linked_doctor_id
from modules.hospital.hms.services.patient_document_files import patient_document_media_type
from modules.hospital.hms.services.user_mgmt import doctor_already_mapped_message


def _user(*, maps_to_doctor: bool, doctor_id: str | None):
    return SimpleNamespace(
        user_type=SimpleNamespace(maps_to_doctor=maps_to_doctor),
        doctor_id=doctor_id,
    )


def test_doctor_desk_menu_is_hospital_only():
    codes = {row[0]: row for row in MENU_DEFINITIONS}
    assert "doctor_desk" in codes
    assert codes["doctor_desk"][1] == "Doctor Desk"
    assert codes["doctor_desk"][2] == "medical_records"
    assert "doctor_desk" in {row[0] for row in HOSPITAL_MENUS}
    assert "doctor_desk" in HOSPITAL_ONLY_MENUS
    assert DOCTOR_DESK_ROLE_GRANTS["Admin"][0] is True
    assert DOCTOR_DESK_ROLE_GRANTS["Billing"] == (True, False, False, False)
    assert DOCTOR_DESK_ROLE_GRANTS["Reception"][0] is True


def test_unlinked_doctor_login_uses_the_shared_error():
    with pytest.raises(HTTPException) as caught:
        linked_doctor_id(_user(maps_to_doctor=True, doctor_id=None))
    assert caught.value.status_code == 400
    assert caught.value.detail == DOCTOR_NOT_LINKED
    assert caught.value.detail == "Doctor login is not linked to a doctor profile"


def test_doctor_login_ignores_other_doctors_and_staff_are_open():
    assert linked_doctor_id(_user(maps_to_doctor=True, doctor_id="doc-1")) == "doc-1"
    assert linked_doctor_id(_user(maps_to_doctor=False, doctor_id=None)) is None


def test_desk_rows_sort_newest_first():
    older = desk_sort_key(date(2026, 1, 1), datetime(2026, 1, 1, tzinfo=timezone.utc))
    newer = desk_sort_key(date(2026, 1, 2), datetime(2026, 1, 2, tzinfo=timezone.utc))
    assert sorted([older, newer], reverse=True)[0] == newer


def test_existing_documents_default_to_scan_and_png_is_served_as_png():
    default = PatientDocument.__table__.c.source.default
    assert default is not None
    assert default.arg == "SCAN"
    assert "created_at" in PatientDocument.__table__.c
    assert "doctor_id" in PatientDocument.__table__.c
    assert "opd_bill_id" in PatientDocument.__table__.c
    assert "single_service_bill_id" in PatientDocument.__table__.c
    assert "entered_by_user_id" in PatientDocument.__table__.c
    media, name = patient_document_media_type("patient-documents/a/doc.png", "pad.png")
    assert media == "image/png"
    assert name == "pad.png"
    pdf_media, pdf_name = patient_document_media_type("patient-documents/a/doc.pdf", "scan")
    assert pdf_media == "application/pdf"
    assert pdf_name == "scan.pdf"
    assert "DEFAULT ''SCAN''" in _PATIENT_DOCUMENT_SQL or "DEFAULT 'SCAN'" in _PATIENT_DOCUMENT_SQL


def test_duplicate_doctor_mapping_message():
    assert doctor_already_mapped_message("ram") == "This doctor is already mapped to active user ram"
