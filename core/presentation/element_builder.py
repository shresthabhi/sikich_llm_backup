"""
Fresh-build element generators — Phase 1 (tables only).

Replaces the template-XML-mutation approach for tables with profile-driven
fresh XML generation. Motivation: PowerPoint and LibreOffice render identical
OOXML markup differently in the presence of `<a:tableStyleId>`, `<a:schemeClr>`
lookups, `<a16:>` extensions, etc. Mutating the template's original XML produces
"works in preview but broken in PowerPoint" cases that are impractical to chase.

This module:

  1. Reads the template's theme palette and resolves schemeClr names → RGB up
     front (`load_theme_colors`).
  2. Profiles an existing source table into a `TableProfile` — geometry,
     per-row styling, fonts, borders — all with resolved RGB values.
  3. Builds a fresh `<a:graphicFrame>` → `<a:tbl>` from that profile +
     LLM-supplied rows. The emitted XML uses only `<a:srgbClr>` + explicit
     `<a:latin typeface="..."/>`, no tableStyleId, no theme references, no
     Microsoft extensions. Every OOXML renderer treats this consistently.

Non-goals for Phase 1: bullets, groups, text boxes, titles. Those continue to
use the old template-mutation path in pptx_engine until later phases.
"""

from __future__ import annotations

import logging
import re
import zipfile
from dataclasses import dataclass, field, asdict
from typing import Optional

from lxml import etree
from pptx.util import Emu

NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
PNS = "http://schemas.openxmlformats.org/presentationml/2006/main"

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────
#  Theme color resolution
# ─────────────────────────────────────────────────────────────────────

@dataclass
class ThemeColors:
    """Resolved theme color palette. Keys are scheme names (dk1/lt1/dk2/lt2/
    accent1..6/hlink/folHlink); values are uppercase 6-char hex strings.
    Includes common aliases (`bg1` → `lt1`, `tx1` → `dk1`).
    """
    colors: dict[str, str]

    def resolve(self, scheme_name: str) -> Optional[str]:
        """Return the hex RGB for a schemeClr value; None if unknown.
        Accepts scheme names OR pass-through 6-char hex strings."""
        if not scheme_name:
            return None
        # OOXML aliases
        aliases = {
            "bg1": "lt1", "background1": "lt1",
            "bg2": "lt2", "background2": "lt2",
            "tx1": "dk1", "text1": "dk1",
            "tx2": "dk2", "text2": "dk2",
        }
        key = aliases.get(scheme_name, scheme_name)
        if key in self.colors:
            return self.colors[key]
        # Pass-through for srgb values
        if re.match(r"^[0-9A-Fa-f]{6}$", scheme_name):
            return scheme_name.upper()
        return None


def load_theme_colors(pptx_path: str) -> ThemeColors:
    """Read ppt/theme/theme1.xml and return a resolved color palette."""
    try:
        with zipfile.ZipFile(pptx_path) as zf:
            theme_names = [
                n for n in zf.namelist()
                if n.startswith("ppt/theme/theme") and n.endswith(".xml")
            ]
            theme_names.sort()
            if not theme_names:
                return ThemeColors({})
            data = zf.read(theme_names[0])
    except Exception as exc:
        logger.warning("load_theme_colors: failed to read %s: %s", pptx_path, exc)
        return ThemeColors({})

    try:
        root = etree.fromstring(data)
    except Exception as exc:
        logger.warning("load_theme_colors: malformed theme XML: %s", exc)
        return ThemeColors({})

    clr_scheme = root.find(f".//{{{NS}}}clrScheme")
    colors: dict[str, str] = {}
    if clr_scheme is None:
        return ThemeColors(colors)
    for child in clr_scheme:
        name = child.tag.split("}")[-1]  # dk1 / lt1 / accent1 / ...
        srgb = child.find(f".//{{{NS}}}srgbClr")
        sysclr = child.find(f".//{{{NS}}}sysClr")
        if srgb is not None:
            val = srgb.get("val")
            if val:
                colors[name] = val.upper()
        elif sysclr is not None:
            # sysClr carries a lastClr attribute as its resolved RGB
            colors[name] = (sysclr.get("lastClr") or "000000").upper()
    return ThemeColors(colors)


# ─────────────────────────────────────────────────────────────────────
#  Table-style palette resolution (ppt/tableStyles.xml)
# ─────────────────────────────────────────────────────────────────────

def _apply_tint_shade(base_hex: str, modifiers: list[tuple[str, int]]) -> str:
    """Apply <a:tint>/<a:shade>/<a:lumMod>/<a:lumOff> modifiers to a base
    RGB hex. `modifiers` is a list of (kind, val_in_1000ths) pairs in the
    order they appear in the XML.

    This is a best-effort linear approximation — OOXML's real formula
    operates in HSL space. For the common Office-table-style use case
    (tint + shade only, values like 20000 / 40000 / 60000) the linear mix
    is within a few RGB points of the true result, which is indistinguishable
    on screen.
    """
    r = int(base_hex[0:2], 16)
    g = int(base_hex[2:4], 16)
    b = int(base_hex[4:6], 16)
    for kind, val in modifiers:
        # val is in 1000ths of a percent (100000 = 100%)
        f = max(0.0, min(1.0, val / 100000))
        if kind == "tint":
            # Mix with white
            r = int(r + (255 - r) * f)
            g = int(g + (255 - g) * f)
            b = int(b + (255 - b) * f)
        elif kind == "shade":
            # Mix with black
            r = int(r * (1 - f))
            g = int(g * (1 - f))
            b = int(b * (1 - f))
        elif kind == "lumMod":
            # Multiply luminance by f (dark effect)
            r = int(r * f)
            g = int(g * f)
            b = int(b * f)
        elif kind == "lumOff":
            # Add (1 - current) * f toward white
            r = int(r + (255 - r) * f)
            g = int(g + (255 - g) * f)
            b = int(b + (255 - b) * f)
    return f"{r:02X}{g:02X}{b:02X}"


def _resolve_color_with_modifiers(
    color_elem: etree._Element, theme: ThemeColors,
) -> Optional[str]:
    """Resolve an <a:srgbClr>/<a:schemeClr>/<a:prstClr>/<a:sysClr> element
    (with optional child <a:tint>/<a:shade>/<a:lumMod>/<a:lumOff>) to a
    6-char hex RGB string.
    """
    if color_elem is None:
        return None
    tag = color_elem.tag.split("}")[-1]
    base = None
    if tag == "srgbClr":
        val = color_elem.get("val")
        if val:
            base = val.upper()
    elif tag == "schemeClr":
        val = color_elem.get("val", "")
        base = theme.resolve(val)
    elif tag == "sysClr":
        base = (color_elem.get("lastClr") or "").upper() or None
    elif tag == "prstClr":
        # Preset colors (a handful of named ones); theme resolves "black" etc.
        name_to_hex = {"black": "000000", "white": "FFFFFF"}
        base = name_to_hex.get(color_elem.get("val", "").lower())
    if base is None:
        return None
    # Collect tint / shade / lumMod / lumOff children
    mods: list[tuple[str, int]] = []
    for child in color_elem:
        kind = child.tag.split("}")[-1]
        if kind in ("tint", "shade", "lumMod", "lumOff"):
            try:
                mods.append((kind, int(child.get("val", "0"))))
            except ValueError:
                pass
    if mods:
        base = _apply_tint_shade(base, mods)
    return base


def _resolve_color_from_container(
    container: Optional[etree._Element], theme: ThemeColors,
) -> Optional[str]:
    """Look inside a container (e.g. <a:solidFill> or <a:tcTxStyle>) for the
    first color element (srgbClr / schemeClr / prstClr / sysClr) and resolve
    it with tint/shade modifiers."""
    if container is None:
        return None
    for tag in ("srgbClr", "schemeClr", "sysClr", "prstClr"):
        el = container.find(f"{{{NS}}}{tag}")
        if el is not None:
            return _resolve_color_with_modifiers(el, theme)
    return None


@dataclass
class TableRegionStyle:
    """Resolved styling for one section of a tableStyle (wholeTbl / firstRow /
    band1H / etc.) — fill + text color, both RGB."""
    fill_rgb: Optional[str] = None
    font_rgb: Optional[str] = None
    bold: bool = False
    italic: bool = False


@dataclass
class TableStylePalette:
    """A parsed <a:tblStyle> entry from ppt/tableStyles.xml, with every
    schemeClr + tint/shade resolved to plain RGB."""
    style_id: str
    style_name: str = ""
    whole_tbl: TableRegionStyle = field(default_factory=TableRegionStyle)
    first_row: TableRegionStyle = field(default_factory=TableRegionStyle)
    last_row: TableRegionStyle = field(default_factory=TableRegionStyle)
    first_col: TableRegionStyle = field(default_factory=TableRegionStyle)
    last_col: TableRegionStyle = field(default_factory=TableRegionStyle)
    band1_h: TableRegionStyle = field(default_factory=TableRegionStyle)
    band2_h: TableRegionStyle = field(default_factory=TableRegionStyle)


def _parse_region(section: etree._Element, theme: ThemeColors) -> TableRegionStyle:
    """Parse <a:wholeTbl> / <a:firstRow> / <a:band1H> / etc. into a
    resolved TableRegionStyle."""
    region = TableRegionStyle()
    # Cell fill: <section>/<a:tcStyle>/<a:fill>/<a:solidFill>/<color>
    tc_style = section.find(f"{{{NS}}}tcStyle")
    if tc_style is not None:
        fill = tc_style.find(f"{{{NS}}}fill")
        if fill is not None:
            sf = fill.find(f"{{{NS}}}solidFill")
            if sf is not None:
                region.fill_rgb = _resolve_color_from_container(sf, theme)
    # Text color + weight: <section>/<a:tcTxStyle>/<color> (direct child, not
    # inside solidFill!)
    tx_style = section.find(f"{{{NS}}}tcTxStyle")
    if tx_style is not None:
        region.font_rgb = _resolve_color_from_container(tx_style, theme)
        b = tx_style.get("b")
        if b == "on" or b == "1" or b == "true":
            region.bold = True
        i = tx_style.get("i")
        if i == "on" or i == "1" or i == "true":
            region.italic = True
    return region


def load_table_styles(pptx_path: str) -> dict[str, TableStylePalette]:
    """Read `ppt/tableStyles.xml` and return a dict of styleId → palette.

    Resolves every `schemeClr` reference (with tint/shade modifiers) to an
    explicit RGB hex string using the template's theme colors. The returned
    palettes are ready for layered resolution in `extract_table_profile` —
    they no longer depend on the theme at render time.
    """
    theme = load_theme_colors(pptx_path)
    try:
        with zipfile.ZipFile(pptx_path) as zf:
            names = [n for n in zf.namelist() if n == "ppt/tableStyles.xml"]
            if not names:
                return {}
            data = zf.read(names[0])
    except Exception as exc:
        logger.warning("load_table_styles: failed to read %s: %s", pptx_path, exc)
        return {}
    try:
        root = etree.fromstring(data)
    except Exception as exc:
        logger.warning("load_table_styles: malformed tableStyles XML: %s", exc)
        return {}

    palettes: dict[str, TableStylePalette] = {}
    for style in root.findall(f"{{{NS}}}tblStyle"):
        sid = style.get("styleId", "")
        palette = TableStylePalette(
            style_id=sid,
            style_name=style.get("styleName", ""),
        )
        sections = {
            "whole_tbl": "wholeTbl",
            "first_row": "firstRow",
            "last_row": "lastRow",
            "first_col": "firstCol",
            "last_col": "lastCol",
            "band1_h": "band1H",
            "band2_h": "band2H",
        }
        for attr, tag in sections.items():
            section_el = style.find(f"{{{NS}}}{tag}")
            if section_el is not None:
                setattr(palette, attr, _parse_region(section_el, theme))
        palettes[sid] = palette
    return palettes


# ─────────────────────────────────────────────────────────────────────
#  Table profile
# ─────────────────────────────────────────────────────────────────────

@dataclass
class CellStyle:
    """Styling for one logical row (header / body / band / footer)."""
    fill_rgb: Optional[str] = None                # None = transparent
    font_rgb: str = "000000"
    font_family: str = "Calibri"
    font_size_hpt: int = 1200                     # hundredths of a point: 1200 = 12pt
    bold: bool = False
    italic: bool = False
    align: str = "l"                              # "l" | "ctr" | "r"
    anchor: str = "ctr"                           # "t" | "ctr" | "b"

    # Richer run-level properties captured in Phase 2b so branded templates
    # with underlined headers / strikethrough annotations / custom letter
    # spacing don't lose that styling on fresh build.
    underline: Optional[str] = None               # "sng" / "dbl" / "none" → <a:rPr u="…">
    strike: Optional[str] = None                  # "sngStrike" / "dblStrike" → <a:rPr strike="…">
    letter_spacing_hpt: Optional[int] = None      # hundredths of a point → <a:rPr spc="…">
    language: Optional[str] = None                # → <a:rPr lang="…">

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "CellStyle":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class BorderSpec:
    """One side of a cell's border.

    `visible=False` corresponds to the template using `<a:noFill/>` inside
    the `<a:lnX>` element — the cell has no painted border on that side,
    even if the element itself is present. Emitting the line as a solidFill
    would draw a border where the template has none.
    """
    visible: bool = True
    rgb: str = "D9D9D9"
    width_emu: int = 6350                           # ~0.5pt
    dash: str = "solid"                             # solid / dash / dot / etc.

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "BorderSpec":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


@dataclass
class RegionBorders:
    """The four edges of a cell's border box."""
    left: BorderSpec = field(default_factory=BorderSpec)
    right: BorderSpec = field(default_factory=BorderSpec)
    top: BorderSpec = field(default_factory=BorderSpec)
    bottom: BorderSpec = field(default_factory=BorderSpec)

    def to_dict(self) -> dict:
        return {
            "left": self.left.to_dict(),
            "right": self.right.to_dict(),
            "top": self.top.to_dict(),
            "bottom": self.bottom.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "RegionBorders":
        return cls(
            left=BorderSpec.from_dict(d.get("left") or {}),
            right=BorderSpec.from_dict(d.get("right") or {}),
            top=BorderSpec.from_dict(d.get("top") or {}),
            bottom=BorderSpec.from_dict(d.get("bottom") or {}),
        )


@dataclass
class TableProfile:
    """Geometry + appearance learned from a template table. Used to build a
    fresh table that renders consistently across OOXML renderers."""
    shape_name: str
    left_emu: int
    top_emu: int
    width_emu: int
    original_height_emu: int
    col_widths_emu: list[int] = field(default_factory=list)
    header_row_height_emu: int = 0                 # 0 if no distinct header row
    body_row_height_emu: int = 0
    footer_row_height_emu: int = 0                 # 0 if no footer
    header_style: CellStyle = field(default_factory=CellStyle)
    body_style: CellStyle = field(default_factory=CellStyle)
    band_style: Optional[CellStyle] = None         # alternating body rows (None = no banding)
    footer_style: Optional[CellStyle] = None       # last-row accent (None = no footer)

    # Per-region borders. All cells use `body_borders` unless the header or
    # footer has its own distinct border (e.g. thicker underline).
    body_borders: RegionBorders = field(default_factory=RegionBorders)
    header_borders: Optional[RegionBorders] = None
    footer_borders: Optional[RegionBorders] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "TableProfile":
        header = CellStyle.from_dict(d.get("header_style") or {})
        body = CellStyle.from_dict(d.get("body_style") or {})
        band = CellStyle.from_dict(d["band_style"]) if d.get("band_style") else None
        footer = CellStyle.from_dict(d["footer_style"]) if d.get("footer_style") else None
        body_b = RegionBorders.from_dict(d.get("body_borders") or {})
        header_b = RegionBorders.from_dict(d["header_borders"]) if d.get("header_borders") else None
        footer_b = RegionBorders.from_dict(d["footer_borders"]) if d.get("footer_borders") else None
        return cls(
            shape_name=d["shape_name"],
            left_emu=d["left_emu"], top_emu=d["top_emu"],
            width_emu=d["width_emu"], original_height_emu=d["original_height_emu"],
            col_widths_emu=list(d.get("col_widths_emu", [])),
            header_row_height_emu=d.get("header_row_height_emu", 0),
            body_row_height_emu=d.get("body_row_height_emu", 0),
            footer_row_height_emu=d.get("footer_row_height_emu", 0),
            header_style=header, body_style=body,
            band_style=band, footer_style=footer,
            body_borders=body_b,
            header_borders=header_b,
            footer_borders=footer_b,
        )


# ─────────────────────────────────────────────────────────────────────
#  Profile extraction
# ─────────────────────────────────────────────────────────────────────

def _extract_cell_fill(tc: etree._Element, theme: ThemeColors) -> Optional[str]:
    """Resolve a cell's <a:tcPr><a:solidFill> to an RGB hex string (or None).

    Handles tint/shade/lumMod/lumOff modifiers on schemeClr references — they
    can substantially darken or lighten the base theme color (e.g. the 2c
    template's Table 3 uses `<a:lumMod val="50000"/>` on accent1 to render a
    much darker blue than the bare accent1 value).
    """
    tcPr = tc.find(f"{{{NS}}}tcPr")
    if tcPr is None:
        return None
    sf = tcPr.find(f"{{{NS}}}solidFill")
    if sf is None:
        return None
    return _resolve_color_from_container(sf, theme)


def _extract_run_font(tc: etree._Element, theme: ThemeColors) -> CellStyle:
    """Resolve the first text run's font properties (color, family, size, bold/italic)."""
    style = CellStyle()
    # Find the first <a:r> with an <a:rPr>
    first_run = tc.find(f".//{{{NS}}}r")
    rpr = first_run.find(f"{{{NS}}}rPr") if first_run is not None else None
    if rpr is None:
        # Fall back to <a:endParaRPr>
        rpr = tc.find(f".//{{{NS}}}endParaRPr")
    if rpr is not None:
        # Font color — resolve with tint/shade/lumMod/lumOff modifiers so
        # schemeClr references like <a:schemeClr val="accent1"><a:lumMod
        # val="50000"/></a:schemeClr> produce the actually-rendered color,
        # not the bare theme base.
        sf = rpr.find(f"{{{NS}}}solidFill")
        if sf is not None:
            resolved = _resolve_color_from_container(sf, theme)
            if resolved:
                style.font_rgb = resolved
        # Size (hundredths of a point)
        sz = rpr.get("sz")
        if sz:
            try:
                style.font_size_hpt = int(sz)
            except ValueError:
                pass
        # Bold / italic
        if rpr.get("b") in ("1", "true"):
            style.bold = True
        if rpr.get("i") in ("1", "true"):
            style.italic = True
        # Typeface
        latin = rpr.find(f"{{{NS}}}latin")
        if latin is not None and latin.get("typeface"):
            style.font_family = latin.get("typeface")
        # Underline / strike / letter spacing / language
        u = rpr.get("u")
        if u and u != "none":
            style.underline = u
        strike = rpr.get("strike")
        if strike and strike != "noStrike":
            style.strike = strike
        spc = rpr.get("spc")
        if spc:
            try:
                style.letter_spacing_hpt = int(spc)
            except ValueError:
                pass
        lang = rpr.get("lang")
        if lang:
            style.language = lang
    # Paragraph alignment
    pPr = tc.find(f".//{{{NS}}}pPr")
    if pPr is not None:
        algn = pPr.get("algn")
        if algn in ("l", "ctr", "r"):
            style.align = algn
    # Vertical anchor from tcPr
    tcPr = tc.find(f"{{{NS}}}tcPr")
    if tcPr is not None:
        anchor = tcPr.get("anchor")
        if anchor in ("t", "ctr", "b"):
            style.anchor = anchor
    return style


def extract_table_profile(
    table_shape, theme: ThemeColors, shape_name: Optional[str] = None,
    table_styles: Optional[dict[str, TableStylePalette]] = None,
) -> TableProfile:
    """Build a TableProfile from a live python-pptx Table shape.

    Reads geometry (position, column widths, row heights), inspects header /
    body / footer rows for fill + font, detects banding by comparing odd vs
    even body rows.

    Layered color resolution:
      1. Direct cell `<a:tcPr><a:solidFill>` + run `<a:rPr><a:solidFill>` win.
      2. If direct fills don't distinguish header / body / band / footer
         (e.g. all cells are `schemeClr bg1` because the template relies on
         the tableStyleId preset), fall back to `table_styles[<style_id>]` —
         the palette parsed from `ppt/tableStyles.xml` with every schemeClr
         + tint/shade resolved to explicit RGB.
    """
    tbl = table_shape.table
    graphic_frame = table_shape._element

    # Geometry from the graphicFrame's <p:xfrm>
    xfrm = graphic_frame.find(f".//{{{PNS}}}xfrm")
    left = top = width = height = 0
    if xfrm is not None:
        off = xfrm.find(f"{{{NS}}}off")
        ext = xfrm.find(f"{{{NS}}}ext")
        if off is not None:
            left = int(off.get("x") or 0)
            top = int(off.get("y") or 0)
        if ext is not None:
            width = int(ext.get("cx") or 0)
            height = int(ext.get("cy") or 0)

    # Column widths
    tbl_elem = tbl._tbl
    grid = tbl_elem.find(f"{{{NS}}}tblGrid")
    col_widths: list[int] = []
    if grid is not None:
        for gc in grid.findall(f"{{{NS}}}gridCol"):
            try:
                col_widths.append(int(gc.get("w") or 0))
            except ValueError:
                col_widths.append(0)

    # Row heights
    trs = tbl_elem.findall(f"{{{NS}}}tr")
    row_heights = [int(tr.get("h") or 0) for tr in trs]
    n_rows = len(trs)

    profile = TableProfile(
        shape_name=shape_name or getattr(table_shape, "name", "Table"),
        left_emu=left, top_emu=top,
        width_emu=width, original_height_emu=height,
        col_widths_emu=col_widths,
    )

    # Style extraction — pick representative cells
    def sample(row_idx: int, col_idx: int = 0) -> tuple[Optional[str], CellStyle]:
        if row_idx >= len(trs):
            return None, CellStyle()
        tcs = trs[row_idx].findall(f"{{{NS}}}tc")
        if col_idx >= len(tcs):
            return None, CellStyle()
        tc = tcs[col_idx]
        return _extract_cell_fill(tc, theme), _extract_run_font(tc, theme)

    # Header: row 0
    hdr_fill, hdr_style = sample(0, 0)
    hdr_style.fill_rgb = hdr_fill
    profile.header_style = hdr_style
    if n_rows > 0:
        profile.header_row_height_emu = row_heights[0] or 0

    # Body: row 1 (if exists)
    if n_rows >= 2:
        body_fill, body_style = sample(1, 0)
        body_style.fill_rgb = body_fill
        profile.body_style = body_style
        # Average body row height (excluding header + possible footer)
        last_is_footer = _detect_footer_row(trs[-1], theme, body_fill) if n_rows >= 3 else False
        body_slice = row_heights[1:-1 if last_is_footer else None]
        body_slice = [h for h in body_slice if h > 0]
        profile.body_row_height_emu = (
            sum(body_slice) // len(body_slice) if body_slice else (row_heights[1] or 0)
        )

    # Banding: if row 2 has a different fill than row 1, treat as band
    if n_rows >= 3:
        band_fill, band_style = sample(2, 0)
        if band_fill and band_fill != profile.body_style.fill_rgb:
            band_style.fill_rgb = band_fill
            profile.band_style = band_style

    # Footer: last row IF it has a different fill than body (an accent row)
    if n_rows >= 3:
        ftr_fill, ftr_style = sample(n_rows - 1, 0)
        if ftr_fill and ftr_fill != profile.body_style.fill_rgb and \
           ftr_fill != (profile.band_style.fill_rgb if profile.band_style else None):
            ftr_style.fill_rgb = ftr_fill
            profile.footer_style = ftr_style
            profile.footer_row_height_emu = row_heights[-1] or 0

    # ── Palette fallback: fill in the gaps from ppt/tableStyles.xml ──
    # When the template's direct cell fills are homogeneous (e.g. all
    # schemeClr bg1), the visual distinction between header/body/band/footer
    # lives in the tableStyle preset. Look it up by the source table's
    # <a:tableStyleId> and fill in any region we couldn't learn from
    # direct fills.
    style_id_el = tbl_elem.find(f"{{{NS}}}tblPr/{{{NS}}}tableStyleId")
    style_id = (style_id_el.text or "").strip() if style_id_el is not None else ""
    palette = (table_styles or {}).get(style_id) if style_id else None

    if palette is not None:
        whole = palette.whole_tbl

        # Header — only override with the palette when the header has no
        # distinct direct fill at all. Any real RGB (including schemeClr
        # with lumMod / tint / shade modifiers, which we now resolve
        # correctly) counts as "distinct" and wins.
        if palette.first_row.fill_rgb and profile.header_style.fill_rgb is None:
            profile.header_style.fill_rgb = palette.first_row.fill_rgb
            if palette.first_row.font_rgb and profile.header_style.font_rgb == "000000":
                profile.header_style.font_rgb = palette.first_row.font_rgb
            if palette.first_row.bold:
                profile.header_style.bold = True

        # Body fill — only fill in from palette if there's genuinely no fill
        # at all on body rows. White (FFFFFF) is a valid choice; don't override.
        if profile.body_style.fill_rgb is None and whole.fill_rgb:
            profile.body_style.fill_rgb = whole.fill_rgb
        if whole.font_rgb and profile.body_style.font_rgb == "000000":
            profile.body_style.font_rgb = whole.font_rgb

        # Banding — DO NOT synthesize from palette. If the template's direct
        # body fills are homogeneous (e.g. all white), the designer means a
        # flat body. Alternating colors only when direct extraction detects
        # them.

        # Footer fallback kept below — only when direct detection didn't find
        # a distinct accent row.

        # Footer — intentionally no palette synthesis. If the direct fills
        # don't distinguish a footer row, the template doesn't have one.

    # ── Borders ────────────────────────────────────────────────────
    # Sample a representative cell per logical region. Body borders are the
    # default; header/footer borders attach only when they differ from body,
    # so the fresh-build can paint distinct header underlines etc. without
    # carrying redundant data.
    def _sample_borders_at(row_idx: int, col_idx: int = 0) -> Optional[RegionBorders]:
        if row_idx >= len(trs):
            return None
        tcs = trs[row_idx].findall(f"{{{NS}}}tc")
        if col_idx >= len(tcs):
            return None
        return _extract_cell_borders(tcs[col_idx], theme)

    body_b = _sample_borders_at(1) if n_rows >= 2 else _sample_borders_at(0)
    if body_b is not None:
        profile.body_borders = body_b

    # Header (row 0) only stored if it differs from body
    hdr_b = _sample_borders_at(0)
    if hdr_b is not None and not _region_borders_equal(hdr_b, profile.body_borders):
        profile.header_borders = hdr_b

    # Footer (last row) only stored if the template flags a distinct footer row
    # AND its borders differ from body.
    if profile.footer_style is not None and n_rows >= 3:
        ftr_b = _sample_borders_at(n_rows - 1)
        if ftr_b is not None and not _region_borders_equal(ftr_b, profile.body_borders):
            profile.footer_borders = ftr_b

    return profile


def _region_borders_equal(a: RegionBorders, b: RegionBorders) -> bool:
    def _eq(x: BorderSpec, y: BorderSpec) -> bool:
        return (x.visible == y.visible and x.rgb == y.rgb
                and x.width_emu == y.width_emu and x.dash == y.dash)
    return (_eq(a.left, b.left) and _eq(a.right, b.right)
            and _eq(a.top, b.top) and _eq(a.bottom, b.bottom))


def _extract_cell_borders(tc: etree._Element, theme: ThemeColors) -> RegionBorders:
    """Read all four border sides from a cell's `<a:tcPr>`.

    For each side (lnL/lnR/lnT/lnB) we capture:
      - visibility (presence of `<a:noFill/>` inside the line → visible=False)
      - color (srgbClr / schemeClr with tint/shade/lumMod modifiers resolved)
      - width (EMU)
      - dash style (from `<a:prstDash val=...>`)
    """
    borders = RegionBorders()
    tcPr = tc.find(f"{{{NS}}}tcPr")
    if tcPr is None:
        return borders

    side_map = {"lnL": "left", "lnR": "right", "lnT": "top", "lnB": "bottom"}
    for tag, attr_name in side_map.items():
        ln = tcPr.find(f"{{{NS}}}{tag}")
        if ln is None:
            continue
        spec = BorderSpec()
        # Width
        try:
            w = int(ln.get("w") or 0)
            if w > 0:
                spec.width_emu = w
        except ValueError:
            pass
        # Dash style
        dash = ln.find(f"{{{NS}}}prstDash")
        if dash is not None and dash.get("val"):
            spec.dash = dash.get("val")
        # Visibility + color
        if ln.find(f"{{{NS}}}noFill") is not None:
            spec.visible = False
        else:
            sf = ln.find(f"{{{NS}}}solidFill")
            if sf is not None:
                resolved = _resolve_color_from_container(sf, theme)
                if resolved:
                    spec.rgb = resolved
                    spec.visible = True
                else:
                    spec.visible = False
            else:
                # Neither noFill nor solidFill — treat as invisible to be safe.
                spec.visible = False
        setattr(borders, attr_name, spec)
    return borders


def _detect_footer_row(tr: etree._Element, theme: ThemeColors,
                       body_fill: Optional[str]) -> bool:
    tcs = tr.findall(f"{{{NS}}}tc")
    if not tcs:
        return False
    fill = _extract_cell_fill(tcs[0], theme)
    return fill is not None and fill != body_fill


# ─────────────────────────────────────────────────────────────────────
#  Fresh-table builder
# ─────────────────────────────────────────────────────────────────────

def _make_solid_fill(color_hex: str) -> etree._Element:
    sf = etree.Element(f"{{{NS}}}solidFill")
    etree.SubElement(sf, f"{{{NS}}}srgbClr", val=color_hex)
    return sf


def _make_border_line(side_tag: str, spec: BorderSpec) -> etree._Element:
    """Build a line element (<a:lnL>/<a:lnR>/<a:lnT>/<a:lnB>) from a BorderSpec.

    `spec.visible=False` emits `<a:noFill/>` so PowerPoint / LibreOffice leave
    that edge un-painted — matches templates that explicitly hide individual
    borders via `<a:noFill/>`.
    """
    ln = etree.Element(f"{{{NS}}}{side_tag}")
    ln.set("w", str(spec.width_emu))
    if spec.visible:
        ln.append(_make_solid_fill(spec.rgb))
    else:
        etree.SubElement(ln, f"{{{NS}}}noFill")
    etree.SubElement(ln, f"{{{NS}}}prstDash", val=spec.dash)
    return ln


def _make_cell_xml(text: str, style: CellStyle, borders: RegionBorders) -> etree._Element:
    """Build a complete <a:tc> element."""
    tc = etree.Element(f"{{{NS}}}tc")

    # txBody
    tx = etree.SubElement(tc, f"{{{NS}}}txBody")
    bodyPr = etree.SubElement(tx, f"{{{NS}}}bodyPr")
    bodyPr.set("anchor", style.anchor)
    etree.SubElement(tx, f"{{{NS}}}lstStyle")

    # Paragraphs: split text on \n to preserve intentional line breaks
    lines = text.split("\n") if text else [""]
    for line in lines:
        p = etree.SubElement(tx, f"{{{NS}}}p")
        etree.SubElement(p, f"{{{NS}}}pPr", algn=style.align)

        r = etree.SubElement(p, f"{{{NS}}}r")
        rPr = etree.SubElement(r, f"{{{NS}}}rPr")
        rPr.set("lang", style.language or "en-US")
        rPr.set("sz", str(style.font_size_hpt))
        if style.bold:
            rPr.set("b", "1")
        if style.italic:
            rPr.set("i", "1")
        if style.underline:
            rPr.set("u", style.underline)
        if style.strike:
            rPr.set("strike", style.strike)
        if style.letter_spacing_hpt is not None:
            rPr.set("spc", str(style.letter_spacing_hpt))
        rPr.append(_make_solid_fill(style.font_rgb))
        etree.SubElement(rPr, f"{{{NS}}}latin", typeface=style.font_family)
        t = etree.SubElement(r, f"{{{NS}}}t")
        t.text = line

    # tcPr — borders + fill + anchor
    tcPr = etree.SubElement(tc, f"{{{NS}}}tcPr")
    tcPr.append(_make_border_line("lnL", borders.left))
    tcPr.append(_make_border_line("lnR", borders.right))
    tcPr.append(_make_border_line("lnT", borders.top))
    tcPr.append(_make_border_line("lnB", borders.bottom))
    if style.fill_rgb:
        tcPr.append(_make_solid_fill(style.fill_rgb))
    else:
        etree.SubElement(tcPr, f"{{{NS}}}noFill")
    tcPr.set("anchor", style.anchor)

    return tc


def _pick_borders_for_row(
    row_idx: int, total_rows: int, profile: TableProfile,
    header_rows: int,
) -> RegionBorders:
    """Return the RegionBorders that apply to a given row index."""
    if row_idx < header_rows and profile.header_borders is not None:
        return profile.header_borders
    if (profile.footer_borders is not None
            and row_idx == total_rows - 1 and total_rows > header_rows + 1):
        return profile.footer_borders
    return profile.body_borders


def _pick_style_for_row(
    row_idx: int, total_rows: int, profile: TableProfile,
    header_rows: int,
) -> CellStyle:
    """Return the CellStyle that applies to a given row index."""
    if row_idx < header_rows:
        return profile.header_style
    if profile.footer_style and row_idx == total_rows - 1 and total_rows > header_rows + 1:
        return profile.footer_style
    if profile.band_style:
        # Alternate after the header. Odd body rows (0-indexed relative to body) get band.
        body_pos = row_idx - header_rows
        if body_pos % 2 == 1:
            return profile.band_style
    return profile.body_style


def build_table(
    slide,
    profile: TableProfile,
    rows: list[list[str]],
    header_rows: int = 1,
) -> None:
    """Append a fresh <a:graphicFrame> table to `slide` using `profile` geometry
    + appearance, populated with `rows`.

    - Column count = max(len(row) for row in rows). Column widths scale the
      profile's original widths proportionally if the column count differs.
    - Dynamic height: header_row_height + N_body * body_row_height +
      footer_row_height (if the profile has a footer AND rows has > header+1).
    - Every cell gets direct RGB fill + explicit font. No tableStyleId.
    """
    if not rows:
        return

    n_rows = len(rows)
    n_cols = max(len(r) for r in rows)

    # Resolve column widths
    col_widths = list(profile.col_widths_emu)
    if not col_widths or len(col_widths) != n_cols:
        # Distribute the profile's total width equally across n_cols
        total = profile.width_emu or sum(col_widths) or (Emu(9144000))  # fallback ~10"
        equal = total // n_cols
        col_widths = [equal] * n_cols

    # Resolve row heights. Dynamic total height based on row count.
    has_footer = profile.footer_style is not None and n_rows > header_rows + 1
    body_h = profile.body_row_height_emu or (profile.original_height_emu // max(n_rows, 1))
    hdr_h = profile.header_row_height_emu or body_h
    ftr_h = profile.footer_row_height_emu if has_footer else 0
    row_heights = []
    for i in range(n_rows):
        if i < header_rows:
            row_heights.append(hdr_h)
        elif has_footer and i == n_rows - 1:
            row_heights.append(ftr_h)
        else:
            row_heights.append(body_h)

    total_height = sum(row_heights)

    # Build the graphicFrame element
    # We construct the XML directly to avoid python-pptx's add_table()
    # applying its own defaults (tableStyleId, etc.).
    gf = etree.Element(f"{{{PNS}}}graphicFrame")
    nvGraphicFramePr = etree.SubElement(gf, f"{{{PNS}}}nvGraphicFramePr")
    cNvPr = etree.SubElement(nvGraphicFramePr, f"{{{PNS}}}cNvPr")
    # Assign a high-ish id (python-pptx manages ids, but for our purposes any
    # non-colliding numeric id works — the slide element's copyNvSpPr pass
    # handles conflicts).
    cNvPr.set("id", "100")
    cNvPr.set("name", profile.shape_name)
    etree.SubElement(nvGraphicFramePr, f"{{{PNS}}}cNvGraphicFramePr")
    etree.SubElement(nvGraphicFramePr, f"{{{PNS}}}nvPr")

    # xfrm (position / size)
    xfrm = etree.SubElement(gf, f"{{{PNS}}}xfrm")
    off = etree.SubElement(xfrm, f"{{{NS}}}off")
    off.set("x", str(profile.left_emu))
    off.set("y", str(profile.top_emu))
    ext = etree.SubElement(xfrm, f"{{{NS}}}ext")
    ext.set("cx", str(sum(col_widths)))
    ext.set("cy", str(total_height))

    # graphic → graphicData → tbl
    graphic = etree.SubElement(gf, f"{{{NS}}}graphic")
    graphicData = etree.SubElement(graphic, f"{{{NS}}}graphicData",
                                    uri="http://schemas.openxmlformats.org/drawingml/2006/table")
    tbl = etree.SubElement(graphicData, f"{{{NS}}}tbl")

    # tblPr — deliberately MINIMAL: no tableStyleId, no firstRow/bandRow, etc.
    tblPr = etree.SubElement(tbl, f"{{{NS}}}tblPr")
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")

    # tblGrid
    tblGrid = etree.SubElement(tbl, f"{{{NS}}}tblGrid")
    for w in col_widths:
        etree.SubElement(tblGrid, f"{{{NS}}}gridCol", w=str(w))

    # Rows
    for ri, row in enumerate(rows):
        style = _pick_style_for_row(ri, n_rows, profile, header_rows)
        borders = _pick_borders_for_row(ri, n_rows, profile, header_rows)
        tr = etree.SubElement(tbl, f"{{{NS}}}tr", h=str(row_heights[ri]))
        for ci in range(n_cols):
            text = row[ci] if ci < len(row) else ""
            tc = _make_cell_xml(str(text), style, borders)
            tr.append(tc)

    # Attach to slide's spTree
    slide.shapes._spTree.append(gf)
