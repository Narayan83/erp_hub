"""Print uses the same page the preview shows."""

from erp_core.printing.local import _PRINT_PS, choose_preview_paper

A4 = ("A4", 827, 1169)
A5 = ("A5", 583, 827)
# A short form created earlier. It must not steal a 210 mm wide preview.
SHORT = ("ERP 2100x1480", 827, 583)


def test_half_a4_prints_across_the_full_width():
    choice = choose_preview_paper(210, 148, [A4, A5, SHORT])
    assert choice["paper_w"] == 827
    assert choice["paper_h"] == 1169
    assert choice["landscape"] is False
    assert choice["draw_top"] is True


def test_a4_portrait_fills_the_page():
    choice = choose_preview_paper(210, 297, [A4, A5])
    assert choice["paper_w"] == 827
    assert choice["paper_h"] == 1169
    assert choice["landscape"] is False
    assert choice["draw_top"] is False


def test_a4_landscape_uses_the_wide_preview():
    choice = choose_preview_paper(297, 210, [A4, A5])
    assert choice["paper_w"] == 827
    assert choice["paper_h"] == 1169
    assert choice["landscape"] is True
    assert choice["draw_top"] is False


def test_a5_portrait_uses_a5():
    choice = choose_preview_paper(148, 210, [A4, A5])
    assert choice["paper_w"] == 583
    assert choice["paper_h"] == 827
    assert choice["landscape"] is False
    assert choice["draw_top"] is False


def test_custom_size_keeps_its_own_page():
    choice = choose_preview_paper(80, 150, [A4, A5, SHORT])
    assert choice["custom"] is True
    assert choice["landscape"] is False
    assert choice["draw_top"] is False


def test_print_script_draws_the_preview_across_the_page_width():
    assert "swappedScore" not in _PRINT_PS
    assert "drawTop" in _PRINT_PS
    assert "Landscape = $true" not in _PRINT_PS
