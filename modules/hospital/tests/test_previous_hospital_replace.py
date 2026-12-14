from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
for path in (ROOT, ROOT / "core", ROOT / "apps" / "api"):
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)

from modules.hospital.hms.services.previous_hospital_migration import _required_dependents


def test_replace_clears_required_child_missing_from_the_old_database():
    fks = [
        {
            "table_name": "patient_registrations",
            "foreign_table": "patients",
            "not_null": True,
        },
        {
            "table_name": "registration_notes",
            "foreign_table": "patient_registrations",
            "not_null": True,
        },
        {
            "table_name": "pathology_bills",
            "foreign_table": "patients",
            "not_null": False,
        },
    ]
    target = {
        "patients": "hospital",
        "patient_registrations": "hospital",
        "registration_notes": "hospital",
        "pathology_bills": "hospital",
    }

    order = _required_dependents({"patients"}, target, fks)

    assert order.index("registration_notes") < order.index("patient_registrations")
    assert "pathology_bills" not in order
    assert "patients" not in order


def test_selected_child_is_not_listed_again():
    fks = [
        {
            "table_name": "patient_registrations",
            "foreign_table": "patients",
            "not_null": True,
        }
    ]
    target = {"patients": "hospital", "patient_registrations": "hospital"}

    assert _required_dependents({"patients", "patient_registrations"}, target, fks) == []
