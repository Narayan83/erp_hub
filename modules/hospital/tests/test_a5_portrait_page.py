"""A5 portrait is a fixed 210 × 148 mm sheet, matching a half A4 fed like A4."""

from erp_core.printing.layouts import STANDARD_PAGES, normalize_layout, paper_mm
from erp_core.printing.page_size_stamp import orient_page_mm, resolve_print_page_mm
from erp_core.printing.renderer import render_bill_html


class _Cfg:
    paper_size = "A5_PORTRAIT"
    custom_width_mm = None
    custom_height_mm = None
    orientation = "landscape"


def test_a5_portrait_is_a_standard_page():
    name, width, height = STANDARD_PAGES["A5_PORTRAIT"]
    assert name == "A5 portrait"
    assert width == 210.0
    assert height == 148.0
    assert paper_mm(None, "A5_PORTRAIT") == (210.0, 148.0)


def test_landscape_does_not_swap_a5_portrait():
    width, height, orientation = orient_page_mm(210.0, 148.0, "landscape", "A5_PORTRAIT")
    assert (width, height, orientation) == (210.0, 148.0, "portrait")


def test_saved_layout_keeps_a5_portrait_size():
    layout = normalize_layout(
        "OPD_BILL",
        {
            "designed": True,
            "active_format": "A5_PORTRAIT",
            "page": {"A5_PORTRAIT": {"orientation": "landscape"}},
        },
    )
    assert layout["page"]["A5_PORTRAIT"]["orientation"] == "portrait"
    width, height, orientation = resolve_print_page_mm(_Cfg(), layout)
    assert (width, height, orientation) == (210.0, 148.0, "portrait")


def test_a5_portrait_keeps_visible_fields_when_the_page_was_never_saved():
    layout = normalize_layout("OPD_BILL", {"designed": True, "active_format": "A4"})
    header = layout["formats"]["A5_PORTRAIT"]["header"]
    name = next(field for field in header if field["id"] == "hospital_name")
    assert name["visible"] is True


def test_a5_portrait_html_matches_the_template_sheet():
    layout = normalize_layout(
        "OPD_BILL",
        {"designed": True, "active_format": "A5_PORTRAIT"},
    )
    html = render_bill_html(
        {"hospital_name": "Clinic", "bill_title": "OPD BILL", "lines": []},
        layout,
        "A5_PORTRAIT",
    )
    assert "@page{size:210mm 148mm;margin:0;}" in html
    assert "data-page-w='210" in html
    assert "data-page-h='148" in html
    assert "data-page-orientation='portrait'" in html
    assert "width:210mm" in html
    assert "height:148mm" in html
