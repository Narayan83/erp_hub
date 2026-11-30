"""Designed bills must print the same boxes the template canvas draws."""

from erp_core.printing.layouts import normalize_layout
from erp_core.printing.renderer import render_bill_html


def _layout(*, free: bool) -> dict:
    return normalize_layout(
        "OPD_BILL",
        {
            "designed": True,
            "active_format": "A6",
            "formats": {
                "A6": {
                    "header": [
                        {
                            "id": "hospital_name",
                            "visible": True,
                            "label": "Hospital name",
                            "align": "center",
                            "x_mm": 1.5,
                            "y_mm": 0,
                            "width_mm": 90,
                            "height_mm": 6,
                            "font_size_pt": 12,
                        },
                        {
                            "id": "bill_title",
                            "visible": True,
                            "label": "Bill title",
                            "align": "center",
                            "x_mm": 1.5,
                            "y_mm": 3,
                            "width_mm": 90,
                            "height_mm": 6,
                            "font_size_pt": 10,
                        },
                    ],
                    "columns": [
                        {
                            "id": "name",
                            "visible": True,
                            "label": "Service",
                            "align": "left",
                            "width": 40,
                            "x_mm": 1.5,
                            "y_mm": 6,
                            "width_mm": 90,
                            "height_mm": 6,
                            "font_size_pt": 9,
                        }
                    ],
                }
            },
            "page": {
                "A6": {
                    "border": True,
                    "margin_top_mm": 5,
                    "margin_right_mm": 5,
                    "margin_bottom_mm": 5,
                    "margin_left_mm": 5,
                    "detail_boxes": True,
                    "free_place": free,
                    "y_origin": "page" if free else "",
                }
            },
        },
    )


def _html(*, free: bool) -> str:
    return render_bill_html(
        {
            "hospital_name": "Vathsalya",
            "bill_title": "OPD BILLING",
            "lines": [{"name": "Consultation charges"}],
        },
        _layout(free=free),
        "A6",
    )


def test_stacked_page_matches_the_designer_grid():
    html = _html(free=False)
    # Stored title Y is 3mm. The canvas packs it under the hospital line instead.
    assert "top:8mm" not in html
    assert "top:10.99mm" in html
    assert "class='hms-page-border'" in html
    assert "left:5mm;top:5mm" in html
    assert "border:1px solid #000" in html
    assert "Consultation charges" in html
    assert "Vathsalya" in html
    assert "@page{size:105mm 148mm;margin:0;}" in html


def test_free_placement_keeps_dragged_y():
    html = _html(free=True)
    assert "top:8mm" in html
    assert "class='hms-page-border'" in html
