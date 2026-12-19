from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.seeds.menu_definitions import MENU_DEFINITIONS
from modules.hospital.hms.services.patient_age import apply_guardian_rule, guardian_applies


def test_hospital_menus_include_district_taluk_and_registration():
    codes = {row[0] for row in MENU_DEFINITIONS}
    assert "district_master" in codes
    assert "taluk_master" in codes
    assert "patient_registration" in codes
    assert "patient_service_sub_masters" in codes


def test_guardian_fields_follow_age_unit():
    assert guardian_applies("3 Days")
    assert guardian_applies("18 Months")
    assert guardian_applies("17 Years")
    assert guardian_applies("0 Years")
    assert not guardian_applies("18 Years")
    assert not guardian_applies("40 Years")
    assert not guardian_applies("")
    assert not guardian_applies(None)


def test_adult_age_clears_accompanier_details():
    payload = {
        "age": "20 Years",
        "accompanied_by": "Parent",
        "accompanied_aadhar": "1234",
        "accompanied_contact": "99999",
        "accompanied_relation": "Mother",
    }
    apply_guardian_rule(payload)
    assert payload["accompanied_by"] is None
    assert payload["accompanied_aadhar"] is None
    assert payload["accompanied_contact"] is None
    assert payload["accompanied_relation"] is None


def test_child_age_keeps_accompanier_details():
    payload = {"age": "4 Months", "accompanied_by": "  Father  ", "phone": "1"}
    apply_guardian_rule(payload)
    assert payload["accompanied_by"] == "Father"
    assert payload["phone"] == "1"
