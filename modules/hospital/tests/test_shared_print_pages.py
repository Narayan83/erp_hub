"""A copied bill page stays separate from the page it was copied from."""

from datetime import datetime, timezone

from erp_core.printing.layouts import apply_shared_pages, collect_shared_pages, normalize_layout


def _page(label: str, *, role: str | None) -> dict:
    page = {"name": "Slip", "width_mm": 148, "height_mm": 210}
    if role:
        page["role"] = role
    return {
        "designed": True,
        "custom_pages": {"CUSTOM_SLIP": page},
        "formats": {"CUSTOM_SLIP": {"header": [{"id": "hospital_name", "label": label}]}},
        "page": {"CUSTOM_SLIP": {"orientation": "portrait", "border": label == "Changed"}},
    }


def test_copy_does_not_replace_the_original_page():
    original = _page("Original", role="template")
    copied = _page("Changed", role="copy")
    shared = collect_shared_pages(
        [
            ("LAB_BILL", copied, datetime(2026, 2, 1, tzinfo=timezone.utc)),
            ("OPD_BILL", original, datetime(2026, 1, 1, tzinfo=timezone.utc)),
        ]
    )
    assert shared["CUSTOM_SLIP"]["format"]["header"][0]["label"] == "Original"
    assert shared["CUSTOM_SLIP"]["source_code"] == "OPD_BILL"

    kept = apply_shared_pages(copied, shared)
    assert kept["formats"]["CUSTOM_SLIP"]["header"][0]["label"] == "Changed"
    assert kept["page"]["CUSTOM_SLIP"]["border"] is True


def test_older_untagged_page_stays_the_source():
    original = _page("Original", role=None)
    copied = _page("Changed", role=None)
    shared = collect_shared_pages(
        [
            ("LAB_BILL", copied, datetime(2026, 3, 1, tzinfo=timezone.utc)),
            ("OPD_BILL", original, datetime(2026, 1, 1, tzinfo=timezone.utc)),
        ]
    )
    assert shared["CUSTOM_SLIP"]["format"]["header"][0]["label"] == "Original"
    assert shared["CUSTOM_SLIP"]["source_code"] == "OPD_BILL"


def test_a_page_with_no_design_still_starts_from_the_original():
    original = _page("Original", role="template")
    shared = collect_shared_pages(
        [("OPD_BILL", original, datetime(2026, 1, 1, tzinfo=timezone.utc))]
    )
    bare = {
        "designed": True,
        "custom_pages": {
            "CUSTOM_SLIP": {"name": "Slip", "width_mm": 148, "height_mm": 210, "role": "copy"}
        },
        "formats": {},
        "page": {},
    }
    started = apply_shared_pages(bare, shared)
    assert started["formats"]["CUSTOM_SLIP"]["header"][0]["label"] == "Original"


def test_normalize_keeps_copy_role():
    saved = normalize_layout("LAB_BILL", _page("Changed", role="copy"))
    assert saved["custom_pages"]["CUSTOM_SLIP"]["role"] == "copy"
