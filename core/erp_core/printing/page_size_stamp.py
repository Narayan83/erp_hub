"""Stamp printable page size onto report HTML for the desktop preview engine."""

from __future__ import annotations

import re
from typing import Any


def _template_orientation(layout: dict[str, Any] | None, fmt: str, fallback: str) -> str:
    """Use the orientation shown in the designer sheet. That is what the designer saves.

    The designer's per-format page meta wins over the Print Master config column so
    a custom page sized 210 × 148 mm set to portrait stays portrait in preview and
    print instead of being relabelled landscape from the config default.
    """
    page_meta = (layout or {}).get("page") or {}
    fmt_u = str(fmt or "").upper()
    meta: dict[str, Any] = {}
    for key, value in page_meta.items():
        if isinstance(value, dict) and str(key).upper() == fmt_u:
            meta = value
            break
    from erp_core.printing.layouts import is_fixed_sheet

    if is_fixed_sheet(fmt_u):
        return "portrait"
    meta_orientation = str(meta.get("orientation") or "").lower()
    if meta_orientation in {"portrait", "landscape"}:
        return meta_orientation
    saved = str(fallback or "").lower()
    if saved in {"portrait", "landscape"}:
        return saved
    return "portrait"


def orient_page_mm(
    width: float, height: float, orientation: str, fmt: str = ""
) -> tuple[float, float, str]:
    """Match the designer sheet.

    A stock size such as A4 is stored tall. Landscape on that stock size is the
    wide sheet (297 × 210). A custom page already has the millimetres you typed,
    so those are not swapped again. A5 portrait is fixed at 210 × 148 mm.
    """
    from erp_core.printing.layouts import is_fixed_sheet

    orientation = orientation if orientation in {"portrait", "landscape"} else "portrait"
    code = str(fmt or "").upper()
    if is_fixed_sheet(code):
        return float(width), float(height), "portrait"
    if orientation == "landscape" and not code.startswith("CUSTOM"):
        return float(height), float(width), orientation
    return float(width), float(height), orientation


def lock_designer_orientation(layout: dict[str, Any] | None, fmt: str, saved: str | None) -> dict[str, Any] | None:
    """Write the designer's orientation onto the page that will be printed."""
    if not isinstance(layout, dict):
        return layout
    code = str(fmt or "").strip().upper()
    if not code or code == "CUSTOM":
        return layout
    orientation = _template_orientation(layout, code, str(saved or ""))
    updated = dict(layout)
    page = dict(updated.get("page") or {})
    meta = dict(page.get(code) or {})
    meta["orientation"] = orientation
    page[code] = meta
    updated["page"] = page
    return updated


def choose_print_template(
    saved_codes: set[str],
    menu_code: str | None,
    *fallbacks: str,
) -> str:
    """Use the template saved in the designer.

    The designer names a document by its menu code. That code is the one Print
    Master, the preview, and the printer must share. An older code is used only
    when the menu itself has no saved template.
    """
    ordered: list[str] = []
    menu = (menu_code or "").strip().upper()
    if menu:
        ordered.append(menu)
    for code in fallbacks:
        code_u = (code or "").strip().upper()
        if code_u and code_u not in ordered:
            ordered.append(code_u)
    saved = {str(code or "").strip().upper() for code in saved_codes if code}
    for code in ordered:
        if code in saved:
            return code
    return ordered[0] if ordered else ""


def resolve_print_format(cfg: Any, layout: dict[str, Any] | None = None) -> str:
    """Page selected in the bill template. A leftover A4 label does not hide it."""
    from erp_core.printing.layouts import STANDARD_PAGES, custom_pages_of, resolve_format

    layout = layout if isinstance(layout, dict) else None
    active = str((layout or {}).get("active_format") or "").strip().upper()
    paper = str(getattr(cfg, "paper_size", None) or "").strip().upper()
    pages = custom_pages_of(layout)
    if active in pages:
        return active
    if paper in pages:
        return paper
    custom_w = getattr(cfg, "custom_width_mm", None)
    custom_h = getattr(cfg, "custom_height_mm", None)
    if custom_w and custom_h and (paper == "CUSTOM" or active in {"", "A4", "CUSTOM"}):
        try:
            width = float(custom_w)
            height = float(custom_h)
        except (TypeError, ValueError):
            width = height = 0
        if width >= 40 and height >= 40 and (
            abs(width - 210.0) > 1.0 or abs(height - 297.0) > 1.0
        ):
            for code, page in pages.items():
                if (
                    abs(float(page["width_mm"]) - width) < 0.6
                    and abs(float(page["height_mm"]) - height) < 0.6
                ):
                    return code
            return "CUSTOM"
    if active in STANDARD_PAGES and not (active == "A4" and paper == "CUSTOM"):
        return active
    if paper in STANDARD_PAGES:
        return paper
    return resolve_format(layout, active or paper or "A4")


def resolve_print_page_mm(cfg: Any, layout: dict[str, Any] | None = None) -> tuple[float, float, str]:
    """Return (width_mm, height_mm, orientation) from the template page, not a default A4."""
    from erp_core.printing.layouts import paper_mm, resolve_format

    orientation = str(getattr(cfg, "orientation", None) or "portrait").lower()
    if orientation not in {"portrait", "landscape"}:
        orientation = "portrait"
    layout = layout if isinstance(layout, dict) else None
    paper = resolve_print_format(cfg, layout)
    fmt = resolve_format(layout, paper)
    if fmt == "CUSTOM":
        width = float(getattr(cfg, "custom_width_mm", None) or 0)
        height = float(getattr(cfg, "custom_height_mm", None) or 0)
    else:
        width, height = paper_mm(layout, fmt)
    orientation = _template_orientation(layout, fmt, orientation)
    return orient_page_mm(width, height, orientation, fmt)


def _page_margin_css(html: str) -> str:
    """Keep a margin already written on the bill. Otherwise use the 5mm default.

    A designed sheet stores its margins inside the page and sets ``@page`` margin
    to 0. Replacing that 0 with 5mm would shrink the page the designer drew.
    """
    match = re.search(r"@page\s*\{[^}]*margin\s*:\s*([^;}]+)", html or "", re.IGNORECASE)
    if not match:
        return "5mm"
    margin = " ".join(match.group(1).split()).lower()
    if margin in {"0", "0mm", "0px"}:
        return "0"
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?mm(?:\s+[0-9]+(?:\.[0-9]+)?mm){0,3}", margin):
        return margin
    return "5mm"


def stamp_page_size_attrs(
    html: str,
    *,
    width_mm: float,
    height_mm: float,
    orientation: str = "portrait",
    paper: str | None = None,
    code: str | None = None,
) -> str:
    """Ensure body data-page-* and @page size exist so desktop preview uses exact mm."""
    if not html or width_mm < 40 or height_mm < 40:
        return html
    orientation = orientation if orientation in {"portrait", "landscape"} else "portrait"
    paper_code = re.sub(r"[^A-Za-z0-9_]", "", (paper or "").strip().upper())[:32]
    report_code = re.sub(r"[^A-Za-z0-9_]", "", (code or "").strip().upper())[:40]
    w = f"{width_mm:g}"
    h = f"{height_mm:g}"

    if re.search(r"data-page-w=", html, re.IGNORECASE):
        html = re.sub(
            r"data-page-w=['\"][^'\"]*['\"]",
            f"data-page-w='{w}'",
            html,
            count=1,
            flags=re.IGNORECASE,
        )
        html = re.sub(
            r"data-page-h=['\"][^'\"]*['\"]",
            f"data-page-h='{h}'",
            html,
            count=1,
            flags=re.IGNORECASE,
        )
        html = re.sub(
            r"data-page-orientation=['\"][^'\"]*['\"]",
            f"data-page-orientation='{orientation}'",
            html,
            count=1,
            flags=re.IGNORECASE,
        )
    else:
        html = re.sub(
            r"<body\b([^>]*)>",
            rf"<body\1 data-page-w='{w}' data-page-h='{h}' data-page-orientation='{orientation}'>",
            html,
            count=1,
            flags=re.IGNORECASE,
        )

    if report_code:
        if re.search(r"data-report-code=", html, re.IGNORECASE):
            html = re.sub(
                r"data-report-code=['\"][^'\"]*['\"]",
                f"data-report-code='{report_code}'",
                html,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            html = re.sub(
                r"<body\b",
                f"<body data-report-code='{report_code}'",
                html,
                count=1,
                flags=re.IGNORECASE,
            )

    if paper_code:
        if re.search(r"data-page-size=", html, re.IGNORECASE):
            html = re.sub(
                r"data-page-size=['\"][^'\"]*['\"]",
                f"data-page-size='{paper_code}'",
                html,
                count=1,
                flags=re.IGNORECASE,
            )
        else:
            html = re.sub(
                r"<body\b",
                f"<body data-page-size='{paper_code}'",
                html,
                count=1,
                flags=re.IGNORECASE,
            )

    page_rule = f"@page{{size:{w}mm {h}mm;margin:{_page_margin_css(html)};}}"
    if re.search(r"@page\s*\{[^}]*size\s*:", html, re.IGNORECASE):
        html = re.sub(
            r"@page\s*\{[^}]*\}",
            page_rule,
            html,
            count=1,
            flags=re.IGNORECASE,
        )
    elif re.search(r"</head>", html, re.IGNORECASE):
        html = re.sub(
            r"</head>",
            f"<style id='hms-page-size'>{page_rule}</style></head>",
            html,
            count=1,
            flags=re.IGNORECASE,
        )
    else:
        html = f"<style id='hms-page-size'>{page_rule}</style>" + html
    return html
