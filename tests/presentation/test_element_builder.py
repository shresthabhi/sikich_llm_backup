"""Unit tests for the fresh-build element generator (Phase 1 — tables only).

These tests exercise `core.presentation.element_builder` end-to-end:
  1. Theme color resolution from a real PPTX.
  2. TableProfile extraction from a live template table.
  3. build_table() emitting a fresh <a:graphicFrame> that uses only direct
     RGB fills + explicit font refs (no tableStyleId, no schemeClr, no
     <a16:> extensions).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches

from core.presentation.element_builder import (
    BorderSpec,
    CellStyle,
    RegionBorders,
    TableProfile,
    TableStylePalette,
    ThemeColors,
    _apply_tint_shade,
    build_table,
    extract_table_profile,
    load_table_styles,
    load_theme_colors,
)

NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


# ── Theme color resolution ─────────────────────────────────────────────

def test_theme_colors_resolve_name_aliases():
    theme = ThemeColors({"dk1": "000000", "lt1": "FFFFFF", "accent1": "4472C4"})
    assert theme.resolve("bg1") == "FFFFFF"
    assert theme.resolve("tx1") == "000000"
    assert theme.resolve("accent1") == "4472C4"
    assert theme.resolve("text1") == "000000"
    assert theme.resolve("lt1") == "FFFFFF"


def test_theme_colors_pass_through_srgb():
    theme = ThemeColors({})
    assert theme.resolve("FF0000") == "FF0000"
    assert theme.resolve("abcdef") == "ABCDEF"
    assert theme.resolve("unknown") is None
    assert theme.resolve("") is None


def test_load_theme_colors_reads_pptx(tmp_path: Path):
    # Build a tiny PPTX from python-pptx defaults; it ships with a default theme
    dst = tmp_path / "tiny.pptx"
    Presentation().save(str(dst))
    theme = load_theme_colors(str(dst))
    # Default theme names we expect
    assert "dk1" in theme.colors
    assert "lt1" in theme.colors
    assert "accent1" in theme.colors
    assert theme.resolve("bg1") == theme.colors["lt1"]


# ── Profile extraction ─────────────────────────────────────────────────

def _make_template_pptx(path: Path,
                         header_fill: RGBColor = RGBColor(0x44, 0x72, 0xC4),
                         body_fill: RGBColor = RGBColor(0xFF, 0xFF, 0xFF),
                         band_fill: RGBColor = RGBColor(0xE7, 0xE6, 0xE6),
                         footer_fill: RGBColor | None = RGBColor(0x00, 0x3D, 0x5B),
                         header_font: RGBColor = RGBColor(0x00, 0xA4, 0x9A),
                         footer_font: RGBColor = RGBColor(0xFF, 0xFF, 0xFF)):
    """Construct a small template-style PPTX with the classic Sikich pattern:
    teal header on blue, alternating body, dark-navy footer with white text.
    Returns the path.
    """
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(6, 3, Inches(1), Inches(1), Inches(8), Inches(4))
    tbl_shape.name = "Tbl"
    tbl = tbl_shape.table
    # Header row
    for c in range(3):
        cell = tbl.cell(0, c)
        cell.fill.solid(); cell.fill.fore_color.rgb = header_fill
        cell.text = f"H{c}"
        run = cell.text_frame.paragraphs[0].runs[0]
        run.font.color.rgb = header_font
        run.font.bold = True
    # Body rows (1..4) alternating
    for r in (1, 3):
        for c in range(3):
            cell = tbl.cell(r, c)
            cell.fill.solid(); cell.fill.fore_color.rgb = body_fill
            cell.text = f"r{r}c{c}"
    for r in (2, 4):
        for c in range(3):
            cell = tbl.cell(r, c)
            cell.fill.solid(); cell.fill.fore_color.rgb = band_fill
            cell.text = f"r{r}c{c}"
    # Footer row 5
    for c in range(3):
        cell = tbl.cell(5, c)
        if footer_fill is not None:
            cell.fill.solid(); cell.fill.fore_color.rgb = footer_fill
        cell.text = f"f{c}"
        run = cell.text_frame.paragraphs[0].runs[0]
        run.font.color.rgb = footer_font
        run.font.bold = True
    prs.save(str(path))
    return path


def test_extract_table_profile_captures_geometry_and_styling(tmp_path: Path):
    src = _make_template_pptx(tmp_path / "src.pptx")
    theme = load_theme_colors(str(src))
    prs = Presentation(str(src))
    tbl_shape = next(s for s in prs.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl_shape, theme)

    # Geometry
    assert profile.left_emu == Inches(1)
    assert profile.top_emu == Inches(1)
    assert profile.width_emu > 0
    assert len(profile.col_widths_emu) == 3

    # Header: direct RGB survived
    assert profile.header_style.fill_rgb == "4472C4"
    assert profile.header_style.font_rgb == "00A49A"
    assert profile.header_style.bold is True

    # Body
    assert profile.body_style.fill_rgb == "FFFFFF"
    # Band (alternating)
    assert profile.band_style is not None
    assert profile.band_style.fill_rgb == "E7E6E6"

    # Footer accent
    assert profile.footer_style is not None
    assert profile.footer_style.fill_rgb == "003D5B"
    assert profile.footer_style.font_rgb == "FFFFFF"


def test_extract_profile_no_footer_when_last_row_matches_body(tmp_path: Path):
    """If the template's last row has the same fill as the body/band, we must
    NOT flag it as a footer."""
    src = _make_template_pptx(tmp_path / "nofooter.pptx",
                               footer_fill=None, footer_font=RGBColor(0, 0, 0))
    theme = load_theme_colors(str(src))
    prs = Presentation(str(src))
    tbl_shape = next(s for s in prs.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl_shape, theme)
    assert profile.footer_style is None


# ── Fresh-build table ─────────────────────────────────────────────────

def test_build_table_emits_fresh_graphicFrame_no_tableStyleId(tmp_path: Path):
    src = _make_template_pptx(tmp_path / "src.pptx")
    theme = load_theme_colors(str(src))
    prs = Presentation(str(src))
    tbl_shape = next(s for s in prs.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl_shape, theme)

    # Remove original + build fresh on a fresh slide
    dst_prs = Presentation()
    dst_slide = dst_prs.slides.add_slide(dst_prs.slide_layouts[6])
    build_table(dst_slide, profile, [
        ["Phase", "Duration", "Deliverable"],
        ["Planning", "1-2 weeks", "Scope doc"],
        ["Migration", "2-4 weeks", "Data moved"],
        ["Training", "1-2 weeks", "Users trained"],
    ])
    out = tmp_path / "out.pptx"
    dst_prs.save(str(out))

    prs_out = Presentation(str(out))
    tbl = next(s for s in prs_out.slides[0].shapes if s.has_table).table
    tbl_elem = tbl._tbl
    tblPr = tbl_elem.find(f"{{{NS}}}tblPr")

    # No tableStyleId, no schemeClr anywhere in the cell tree
    assert tblPr.find(f"{{{NS}}}tableStyleId") is None
    assert tbl_elem.find(f".//{{{NS}}}schemeClr") is None
    # No Microsoft a16 extensions (colId/rowId) that cause PowerPoint-only
    # rendering quirks
    for el in tbl_elem.iter():
        assert "a16" not in el.tag and "colId" not in el.tag and "rowId" not in el.tag, (
            f"unexpected Microsoft extension element: {el.tag}"
        )
    # Cell count matches requested
    assert len(tbl.rows) == 4
    assert len(tbl.columns) == 3
    # Row 0 header text + band presence
    assert tbl.cell(0, 0).text == "Phase"
    assert tbl.cell(3, 2).text == "Users trained"


def test_build_table_header_uses_profile_colors(tmp_path: Path):
    src = _make_template_pptx(tmp_path / "src.pptx")
    theme = load_theme_colors(str(src))
    prs = Presentation(str(src))
    tbl_shape = next(s for s in prs.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl_shape, theme)

    dst_prs = Presentation()
    dst_slide = dst_prs.slides.add_slide(dst_prs.slide_layouts[6])
    build_table(dst_slide, profile, [["h0", "h1", "h2"], ["a", "b", "c"]])
    out = tmp_path / "out.pptx"
    dst_prs.save(str(out))

    prs_out = Presentation(str(out))
    tbl = next(s for s in prs_out.slides[0].shapes if s.has_table).table
    # Header cell (0,0) — must carry direct srgbClr fill matching profile.
    tc = tbl.cell(0, 0)._tc
    tcPr = tc.find(f"{{{NS}}}tcPr")
    sf = tcPr.find(f"{{{NS}}}solidFill")
    srgb = sf.find(f"{{{NS}}}srgbClr")
    assert srgb.get("val") == "4472C4"
    # Header font color explicit srgbClr, not schemeClr
    run_color = tc.find(f".//{{{NS}}}r/{{{NS}}}rPr/{{{NS}}}solidFill/{{{NS}}}srgbClr")
    assert run_color is not None
    assert run_color.get("val") == "00A49A"


def test_build_table_footer_applied_only_when_row_count_justifies(tmp_path: Path):
    src = _make_template_pptx(tmp_path / "src.pptx")
    theme = load_theme_colors(str(src))
    prs = Presentation(str(src))
    tbl_shape = next(s for s in prs.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl_shape, theme)

    # With enough rows, the last row should get the footer style
    dst_prs = Presentation()
    dst_slide = dst_prs.slides.add_slide(dst_prs.slide_layouts[6])
    build_table(dst_slide, profile, [
        ["h0", "h1", "h2"],
        ["b0", "b1", "b2"],
        ["f0", "f1", "f2"],
    ])
    out = tmp_path / "with_footer.pptx"
    dst_prs.save(str(out))
    prs_out = Presentation(str(out))
    tbl = next(s for s in prs_out.slides[0].shapes if s.has_table).table
    last_tc = tbl.cell(2, 0)._tc
    tcPr = last_tc.find(f"{{{NS}}}tcPr")
    sf = tcPr.find(f"{{{NS}}}solidFill")
    assert sf.find(f"{{{NS}}}srgbClr").get("val") == "003D5B"


def test_build_table_honors_multiline_text(tmp_path: Path):
    src = _make_template_pptx(tmp_path / "src.pptx")
    theme = load_theme_colors(str(src))
    prs = Presentation(str(src))
    tbl_shape = next(s for s in prs.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl_shape, theme)

    dst_prs = Presentation()
    dst_slide = dst_prs.slides.add_slide(dst_prs.slide_layouts[6])
    build_table(dst_slide, profile, [
        ["H0", "H1", "H2"],
        ["a\nb", "just b", "c"],
    ])
    out = tmp_path / "ml.pptx"
    dst_prs.save(str(out))
    prs_out = Presentation(str(out))
    tbl = next(s for s in prs_out.slides[0].shapes if s.has_table).table
    assert tbl.cell(1, 0).text_frame.text == "a\nb"


def test_build_table_extra_columns_get_equal_widths(tmp_path: Path):
    """If LLM data has more cols than the profile's col_widths list, the builder
    falls back to equal-width columns summed to the profile's total width."""
    profile = TableProfile(
        shape_name="T",
        left_emu=0, top_emu=0, width_emu=6_000_000, original_height_emu=1_000_000,
        col_widths_emu=[3_000_000, 3_000_000],          # 2-column profile
        header_row_height_emu=400_000,
        body_row_height_emu=200_000,
        header_style=CellStyle(fill_rgb="333333", font_rgb="FFFFFF"),
        body_style=CellStyle(fill_rgb="FFFFFF", font_rgb="000000"),
    )
    dst_prs = Presentation()
    dst_slide = dst_prs.slides.add_slide(dst_prs.slide_layouts[6])
    build_table(dst_slide, profile, [
        ["A", "B", "C", "D"],
        ["1", "2", "3", "4"],
    ])
    out = tmp_path / "wider.pptx"
    dst_prs.save(str(out))
    prs_out = Presentation(str(out))
    tbl = next(s for s in prs_out.slides[0].shapes if s.has_table).table
    assert len(tbl.columns) == 4
    widths = [c.width for c in tbl.columns]
    # Equal distribution
    assert widths[0] == widths[1] == widths[2] == widths[3]
    # Sum matches profile's total width (allowing 1-EMU rounding slack)
    assert abs(sum(widths) - 6_000_000) <= 4


def test_build_table_dynamic_height_scales_with_row_count(tmp_path: Path):
    profile = TableProfile(
        shape_name="T",
        left_emu=0, top_emu=0, width_emu=6_000_000, original_height_emu=2_000_000,
        col_widths_emu=[3_000_000, 3_000_000],
        header_row_height_emu=500_000,
        body_row_height_emu=200_000,
        header_style=CellStyle(fill_rgb="333333", font_rgb="FFFFFF"),
        body_style=CellStyle(fill_rgb="FFFFFF", font_rgb="000000"),
    )
    dst_prs = Presentation()
    dst_slide = dst_prs.slides.add_slide(dst_prs.slide_layouts[6])
    build_table(dst_slide, profile,
                [["H0", "H1"]] + [["x", "y"]] * 5)  # 1 header + 5 body = 6 rows
    out = tmp_path / "dyn.pptx"
    dst_prs.save(str(out))
    prs_out = Presentation(str(out))
    tbl_shape = next(s for s in prs_out.slides[0].shapes if s.has_table)
    # Total height = 500k + 5 * 200k = 1.5M
    assert tbl_shape.height == 500_000 + 5 * 200_000


# ── Phase 2a — tableStyle palette resolution ────────────────────────

def test_apply_tint_lightens_base_color():
    # 20% tint on 4472C4 (accent1) should move toward white by 20%
    result = _apply_tint_shade("4472C4", [("tint", 20000)])
    # R: 68 + (255-68)*0.2 = 105.4 → 105 → 0x69
    # G: 114 + (255-114)*0.2 = 142.2 → 142 → 0x8E
    # B: 196 + (255-196)*0.2 = 207.8 → 207 → 0xCF
    assert result == "698ECF"


def test_apply_shade_darkens_base_color():
    # 50% shade on a mid-gray should halve each channel
    result = _apply_tint_shade("808080", [("shade", 50000)])
    # 128 * (1 - 0.5) = 64 → 0x40
    assert result == "404040"


def test_load_table_styles_parses_template_tableStyleId():
    """The 2c template's main tableStyle (Medium Style 2 - Accent 1) should
    resolve firstRow to accent1 and bands to tinted accent1."""
    src = "Files/Templates/2c - LegalTech Pricing Proposal Template Modified.pptx"
    palettes = load_table_styles(src)
    target = "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"
    assert target in palettes
    p = palettes[target]
    # accent1 is 4472C4 in this template's theme; palette stores it resolved
    assert p.first_row.fill_rgb == "4472C4"
    assert p.first_row.font_rgb == "FFFFFF"
    assert p.first_row.bold is True
    # band1H = 40% tint of accent1 ≈ 8EAADB
    assert p.band1_h.fill_rgb == "8EAADB"
    # wholeTbl = 20% tint of accent1 ≈ 698ECF
    assert p.whole_tbl.fill_rgb == "698ECF"


def test_extract_profile_resolves_lumMod_on_header_schemeClr(tmp_path):
    """Template table Table 3 has an accent1 schemeClr with <a:lumMod val=50000>
    on its header cells, which darkens the base accent1 (4472C4) into a navy
    (223962). The extractor must apply the lumMod so the generated deck
    matches what the template actually renders — not the bare accent1 color.

    The body stays white and no banding/footer is synthesized, matching the
    template's direct fills exactly (policy: no palette-derived colors).
    """
    src = "Files/Templates/2c - LegalTech Pricing Proposal Template Modified.pptx"
    theme = load_theme_colors(src)
    palettes = load_table_styles(src)
    prs = Presentation(src)
    tbl_shape = next(s for s in prs.slides[5].shapes if s.has_table and s.name == "Table 3")
    profile = extract_table_profile(tbl_shape, theme, table_styles=palettes)
    # Header: darkened accent1 (accent1 4472C4 * 50% luminance ≈ 223962)
    assert profile.header_style.fill_rgb == "223962"
    # Body: white, direct from the schemeClr=bg1 fills. No palette override.
    assert profile.body_style.fill_rgb == "FFFFFF"
    # No synthesized banding — all body cells are white in the template.
    assert profile.band_style is None
    # No synthesized footer either.
    assert profile.footer_style is None


def test_extract_profile_respects_explicit_body_fills(tmp_path):
    """Table 34 has an explicit dark-navy footer cell, which signals the
    designer chose explicit fills. The palette must NOT override body/band
    for this case — direct extraction wins."""
    src = "Files/Templates/2c - LegalTech Pricing Proposal Template Modified.pptx"
    theme = load_theme_colors(src)
    palettes = load_table_styles(src)
    prs = Presentation(src)
    tbl_shape = next(s for s in prs.slides[4].shapes if s.has_table and s.name == "Table 34")
    profile = extract_table_profile(tbl_shape, theme, table_styles=palettes)
    # Body stays white (not palette-overridden to accent1 tint)
    assert profile.body_style.fill_rgb == "FFFFFF"
    # Footer kept explicit dark-navy
    assert profile.footer_style is not None
    assert profile.footer_style.fill_rgb == "003D5B"


# ── Phase 2b — richer font-style capture ─────────────────────────────

def test_cell_style_captures_underline_strike_spacing_language(tmp_path):
    from pptx import Presentation
    from pptx.util import Inches, Pt as _Pt
    from lxml import etree as _et
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

    src = tmp_path / "styled.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tbl_shape = slide.shapes.add_table(1, 1, Inches(1), Inches(1), Inches(4), Inches(1))
    tbl_shape.name = "T"
    cell = tbl_shape.table.cell(0, 0)
    cell.text = "styled"
    run = cell.text_frame.paragraphs[0].runs[0]
    run.font.size = _Pt(14)
    # Inject u/strike/spc/lang on the rPr directly
    r_elem = run._r
    rpr = r_elem.find(f"{{{NS}}}rPr")
    rpr.set("u", "sng")
    rpr.set("strike", "sngStrike")
    rpr.set("spc", "100")
    rpr.set("lang", "en-GB")
    prs.save(str(src))

    theme = load_theme_colors(str(src))
    prs2 = Presentation(str(src))
    tbl = next(s for s in prs2.slides[0].shapes if s.has_table)
    profile = extract_table_profile(tbl, theme)
    assert profile.header_style.underline == "sng"
    assert profile.header_style.strike == "sngStrike"
    assert profile.header_style.letter_spacing_hpt == 100
    assert profile.header_style.language == "en-GB"


def test_build_table_emits_underline_and_strike():
    """The fresh-build path must emit u/strike/spc attrs on runs when the
    profile specifies them."""
    profile = TableProfile(
        shape_name="T",
        left_emu=0, top_emu=0, width_emu=6_000_000, original_height_emu=1_000_000,
        col_widths_emu=[6_000_000],
        header_row_height_emu=400_000,
        body_row_height_emu=200_000,
        header_style=CellStyle(
            fill_rgb="333333", font_rgb="FFFFFF",
            underline="sng", strike="sngStrike",
            letter_spacing_hpt=50, language="en-GB",
        ),
        body_style=CellStyle(fill_rgb="FFFFFF", font_rgb="000000"),
    )
    dst = Presentation()
    slide = dst.slides.add_slide(dst.slide_layouts[6])
    build_table(slide, profile, [["hdr"], ["body"]])

    from lxml import etree as _et
    NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
    tbl_shape = next(s for s in slide.shapes if s.has_table)
    header_run = tbl_shape.table.cell(0, 0)._tc.find(f".//{{{NS}}}r")
    rPr = header_run.find(f"{{{NS}}}rPr")
    assert rPr.get("u") == "sng"
    assert rPr.get("strike") == "sngStrike"
    assert rPr.get("spc") == "50"
    assert rPr.get("lang") == "en-GB"


# ── Phase 2d — per-side border capture ───────────────────────────────

def test_extract_profile_captures_per_side_borders_for_table3():
    """Table 3 body cells have: all sides noFill EXCEPT bottom which is a
    thin gray BFBFBF line. The header has all sides noFill. Engine must
    preserve this faithfully so the fresh table has a thin gray row-separator
    without drawing extra visible borders."""
    src = "Files/Templates/2c - LegalTech Pricing Proposal Template Modified.pptx"
    theme = load_theme_colors(src)
    palettes = load_table_styles(src)
    prs = Presentation(src)
    tbl = next(s for s in prs.slides[5].shapes if s.has_table and s.name == "Table 3")
    profile = extract_table_profile(tbl, theme, table_styles=palettes)

    # Body: bottom visible (BFBFBF), others noFill
    assert profile.body_borders.left.visible is False
    assert profile.body_borders.right.visible is False
    assert profile.body_borders.top.visible is False
    assert profile.body_borders.bottom.visible is True
    assert profile.body_borders.bottom.rgb == "BFBFBF"

    # Header: all sides noFill (distinct from body → stored separately)
    assert profile.header_borders is not None
    assert profile.header_borders.left.visible is False
    assert profile.header_borders.right.visible is False
    assert profile.header_borders.top.visible is False
    assert profile.header_borders.bottom.visible is False


def test_build_table_emits_noFill_border_on_invisible_sides(tmp_path):
    """When a BorderSpec is visible=False, the emitted <a:lnX> should have
    <a:noFill/>, NOT <a:solidFill>. Otherwise PowerPoint paints the border."""
    profile = TableProfile(
        shape_name="T",
        left_emu=0, top_emu=0, width_emu=6_000_000, original_height_emu=1_000_000,
        col_widths_emu=[6_000_000],
        header_row_height_emu=400_000,
        body_row_height_emu=200_000,
        header_style=CellStyle(fill_rgb="333333", font_rgb="FFFFFF"),
        body_style=CellStyle(fill_rgb="FFFFFF", font_rgb="000000"),
        body_borders=RegionBorders(
            left=BorderSpec(visible=False),
            right=BorderSpec(visible=False),
            top=BorderSpec(visible=False),
            bottom=BorderSpec(visible=True, rgb="BFBFBF", width_emu=3175),
        ),
    )
    dst = Presentation()
    slide = dst.slides.add_slide(dst.slide_layouts[6])
    build_table(slide, profile, [["hdr"], ["body"]])

    tbl = next(s for s in slide.shapes if s.has_table).table
    # Body row (row 1) — inspect its tc tcPr
    body_tc = tbl.cell(1, 0)._tc
    tcPr = body_tc.find(f"{{{NS}}}tcPr")
    lnL = tcPr.find(f"{{{NS}}}lnL")
    lnB = tcPr.find(f"{{{NS}}}lnB")
    assert lnL.find(f"{{{NS}}}noFill") is not None, \
        "invisible left border should emit <a:noFill/>"
    assert lnL.find(f"{{{NS}}}solidFill") is None
    # Visible bottom border has srgbClr BFBFBF
    bsrgb = lnB.find(f".//{{{NS}}}srgbClr")
    assert bsrgb is not None
    assert bsrgb.get("val") == "BFBFBF"
    assert lnB.find(f"{{{NS}}}noFill") is None


def test_build_table_uses_header_borders_when_distinct(tmp_path):
    """A profile with distinct header_borders must paint them on the header
    row, with body rows using body_borders."""
    profile = TableProfile(
        shape_name="T",
        left_emu=0, top_emu=0, width_emu=4_000_000, original_height_emu=800_000,
        col_widths_emu=[4_000_000],
        header_row_height_emu=300_000,
        body_row_height_emu=200_000,
        header_style=CellStyle(fill_rgb="223962", font_rgb="FFFFFF"),
        body_style=CellStyle(fill_rgb="FFFFFF", font_rgb="000000"),
        body_borders=RegionBorders(
            bottom=BorderSpec(visible=True, rgb="BFBFBF", width_emu=3175),
            left=BorderSpec(visible=False),
            right=BorderSpec(visible=False),
            top=BorderSpec(visible=False),
        ),
        header_borders=RegionBorders(
            bottom=BorderSpec(visible=True, rgb="FFFFFF", width_emu=38100),
            left=BorderSpec(visible=False),
            right=BorderSpec(visible=False),
            top=BorderSpec(visible=False),
        ),
    )
    dst = Presentation()
    slide = dst.slides.add_slide(dst.slide_layouts[6])
    build_table(slide, profile, [["H"], ["b1"], ["b2"]])

    tbl = next(s for s in slide.shapes if s.has_table).table
    # Header row uses header_borders (bottom white, thicker 38100)
    hdr_lnB = tbl.cell(0, 0)._tc.find(f"{{{NS}}}tcPr").find(f"{{{NS}}}lnB")
    assert hdr_lnB.get("w") == "38100"
    assert hdr_lnB.find(f".//{{{NS}}}srgbClr").get("val") == "FFFFFF"
    # Body row uses body_borders (bottom gray, thinner 3175)
    body_lnB = tbl.cell(1, 0)._tc.find(f"{{{NS}}}tcPr").find(f"{{{NS}}}lnB")
    assert body_lnB.get("w") == "3175"
    assert body_lnB.find(f".//{{{NS}}}srgbClr").get("val") == "BFBFBF"
