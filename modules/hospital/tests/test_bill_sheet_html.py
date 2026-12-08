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
    # Hairline sits on each box. A second SVG stroke used to cut through the words.
    assert "border:0.25mm solid #000" in html
    assert "left:5.25mm" in html
    assert "<rect " not in html
    assert "Consultation charges" in html
    assert "Vathsalya" in html
    assert "@page{size:105mm 148mm;margin:0;}" in html


def test_turning_a_box_off_keeps_the_value():
    layout = _layout(free=False)
    layout["formats"]["A6"]["header"][0]["print_box"] = False
    html = render_bill_html(
        {"hospital_name": "Vathsalya", "bill_title": "OPD BILLING", "lines": [{"name": "Consultation charges"}]},
        layout,
        "A6",
    )
    name_at = html.find("Vathsalya")
    assert name_at > 0
    name_box = html.rfind("<div class='hms-box'", 0, name_at)
    name_style = html[name_box:name_at]
    assert "border:0.25mm solid #000" not in name_style
    title_at = html.find(">OPD BILLING</span>")
    title_box = html.rfind("<div class='hms-box'", 0, title_at)
    assert "border:0.25mm solid #000" in html[title_box:title_at]


def test_free_placement_keeps_dragged_y():
    html = _html(free=True)
    assert "top:8mm" in html
    assert "border:0.25mm solid #000" in html


def test_menu_template_code_wins_over_the_shared_bill():
    """The designer saves Opd Billing as SSO_OPD_BILLING. Print must use that row."""
    from erp_core.printing.layouts import layout_family
    from erp_core.printing.page_size_stamp import choose_print_template

    assert layout_family("SSO_OPD_BILLING") == "SINGLE_SERVICE_OPD"
    assert layout_family("SBT_SCAN") == "SHORT_BILL"
    assert (
        choose_print_template({"SSO_OPD_BILLING"}, "sso_opd_billing", "SSO" + "ab" * 16, "SINGLE_SERVICE_OPD")
        == "SSO_OPD_BILLING"
    )
    assert choose_print_template(set(), "sso_opd_billing", "SINGLE_SERVICE_OPD") == "SSO_OPD_BILLING"


def test_inserted_line_and_border_are_printed_strokes():
    layout = _layout(free=True)
    layout["page"]["A6"]["shapes"] = [
        {
            "id": "line_1",
            "kind": "line",
            "axis": "h",
            "x_mm": 4,
            "y_mm": 20,
            "length_mm": 50,
            "width_mm": 50,
            "height_mm": 0.4,
        },
        {
            "id": "box_1",
            "kind": "rect",
            "x_mm": 8,
            "y_mm": 30,
            "length_mm": 40,
            "width_mm": 40,
            "height_mm": 16,
        },
    ]
    html = render_bill_html({"hospital_name": "Vathsalya", "lines": [{"name": "Consultation charges"}]}, layout, "A6")
    assert "class='hms-rule'" in html
    assert "width:50mm" in html
    assert "class='hms-shape'" in html
    assert "height:0mm" not in html
    assert "<rect " not in html


def test_totals_caption_and_amount_sit_at_opposite_ends():
    layout = _layout(free=True)
    layout["formats"]["A6"]["totals"] = [
        {
            "id": "gross_amount",
            "visible": True,
            "label": "Gross",
            "align": "right",
            "x_mm": 20,
            "y_mm": 70,
            "width_mm": 60,
            "height_mm": 5,
            "font_size_pt": 7,
        }
    ]
    html = render_bill_html(
        {
            "hospital_name": "Vathsalya",
            "gross_amount": "1,250.00",
            "lines": [{"name": "Consultation charges"}],
        },
        layout,
        "A6",
    )
    assert "justify-content:space-between" in html
    assert ">Gross</span>" in html
    assert ">1,250.00</span>" in html
    assert "Gross  1,250.00" not in html


def test_designed_menu_template_stamps_a6_portrait():
    layout = normalize_layout(
        "SSO_OPD_BILLING",
        {
            "designed": True,
            "active_format": "A6",
            "page": {"A6": {"orientation": "portrait", "margin_top_mm": 5, "margin_right_mm": 5, "margin_bottom_mm": 5, "margin_left_mm": 5}},
            "formats": {
                "A6": {
                    "header": [
                        {
                            "id": "hospital_name",
                            "visible": True,
                            "x_mm": 5,
                            "y_mm": 5,
                            "width_mm": 90,
                            "height_mm": 8,
                        }
                    ]
                }
            },
        },
    )
    html = render_bill_html({"hospital_name": "Vathsalya Health Care", "bill_title": "OPD BILLING"}, layout, "A6")
    assert "data-page-orientation='portrait'" in html
    assert "data-page-w='105" in html
    assert "data-page-h='148" in html
    assert "@page{size:105mm 148mm;margin:0;}" in html
