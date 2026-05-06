"""Build visual charts (timeline/gantt, process flow) on PPTX slides using shapes."""

import logging
import re

from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

logger = logging.getLogger(__name__)

FONT = "Calibri"

# Sikich-inspired color palette for chart elements
CHART_COLORS = [
    RGBColor(0x40, 0x6E, 0xB4),  # Blue
    RGBColor(0xF0, 0xA0, 0x30),  # Orange
    RGBColor(0x24, 0x96, 0x6B),  # Teal
    RGBColor(0x2C, 0x3E, 0x50),  # Dark blue-gray
    RGBColor(0xE0, 0x4B, 0x4B),  # Red
    RGBColor(0x5D, 0xB0, 0xD7),  # Light blue
    RGBColor(0x12, 0x4E, 0x30),  # Deep green
    RGBColor(0x73, 0xF1, 0xDD),  # Teal mint
]

WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLACK = RGBColor(0x00, 0x00, 0x00)
LIGHT_GRAY = RGBColor(0xF0, 0xF0, 0xF0)
MID_GRAY = RGBColor(0xE0, 0xE0, 0xE0)
DARK_GRAY = RGBColor(0x66, 0x66, 0x66)


def _add_text_shape(slide, left, top, width, height, text, size=10,
                    color=BLACK, bold=False, align=PP_ALIGN.LEFT,
                    anchor=MSO_ANCHOR.MIDDLE):
    """Add a text box with specific styling."""
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(size)
    p.font.color.rgb = color
    p.font.name = FONT
    p.font.bold = bold
    p.alignment = align
    return tb


def _add_rect(slide, left, top, width, height, fill_color, name="Rect"):
    """Add a filled rectangle shape."""
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    shape.name = name
    return shape


def _add_rounded_rect(slide, left, top, width, height, fill_color, name="Bar"):
    """Add a rounded rectangle (used for gantt bars)."""
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    shape.name = name
    # Make corners less round
    shape.adjustments[0] = 0.1
    return shape


_RANGE_RE = re.compile(r"(\d+)\s*(?:-|–|—|to|through|thru)\s*(\d+)", re.IGNORECASE)
_SINGLE_NUM_RE = re.compile(r"\d+")


def _parse_range(text) -> tuple[int, int] | None:
    """Extract a (low, high) numeric range from a label like 'Week 1-2' / 'Month 3' / '1 to 5'.

    Returns None if no number is found. A single number becomes (n, n).
    """
    if text is None:
        return None
    s = str(text)
    m = _RANGE_RE.search(s)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        return (lo, hi) if lo <= hi else (hi, lo)
    m2 = _SINGLE_NUM_RE.search(s)
    if m2:
        n = int(m2.group(0))
        return (n, n)
    return None


def _compute_column_layout(
    col_ranges: list, chart_width: int,
) -> tuple[list[int], list[int]]:
    """Return `(col_widths, col_offsets)` for a Gantt chart.

    If every column label has a parseable numeric range (e.g. "Week 1-2",
    "Week 3-8"), widths are proportional to the number of units each column
    spans. When any label fails to parse, fall back to equal widths — an
    all-or-nothing rule avoids mixing modes within one chart.

    `col_offsets[j]` = left edge of column j in EMU, relative to the chart
    left edge. `col_offsets[-1]` = chart_width, so bars that span columns
    `start..end` can compute `bar_left = col_offsets[start]` and
    `bar_width = col_offsets[end] - col_offsets[start]`.
    """
    n = len(col_ranges)
    if n == 0:
        return [], [0]

    if all(r is not None for r in col_ranges):
        # Each column represents (hi - lo + 1) time units (weeks / months).
        # Guard against reversed or zero-width ranges by clamping to >= 1.
        durations = [max(1, hi - lo + 1) for (lo, hi) in col_ranges]
        total = sum(durations)
        col_widths = [int(chart_width * d / total) for d in durations]
        # Put any integer-division remainder on the last column so offsets
        # sum exactly to chart_width — the rightmost bar ends on the edge.
        col_widths[-1] += chart_width - sum(col_widths)
    else:
        equal = int(chart_width / n)
        col_widths = [equal] * n
        col_widths[-1] += chart_width - equal * n

    col_offsets = [0]
    for w in col_widths:
        col_offsets.append(col_offsets[-1] + w)
    return col_widths, col_offsets


def _map_item_to_columns(item: dict, columns: list, col_ranges: list) -> tuple[int, int] | None:
    """Resolve an item's (start, end) column indices from any of the input
    formats the LLM might use.

    Priority (first match wins):
      1. `columns: ["Week 9-12", ...]` — list of column labels it spans
      2. `column: "Week 9-12"` — single column label
      3. `start_week` + `end_week` — raw numeric week range
      4. Parse `label_range` / `bar_text` / `sublabel` for a numeric range
      5. `start` + `end` integers (kept for backward compatibility)

    Returns a pair (start_idx, end_idx) where end is exclusive, or None if
    nothing resolves.
    """
    num_cols = len(columns)

    def _lookup_label(label: str) -> int | None:
        if not label:
            return None
        for i, col in enumerate(columns):
            if str(col).strip().lower() == str(label).strip().lower():
                return i
        return None

    def _range_from_numeric(lo: int, hi: int) -> tuple[int, int] | None:
        start_idx = None
        end_idx = None
        for i, rng in enumerate(col_ranges):
            if rng is None:
                continue
            clo, chi = rng
            if clo <= lo <= chi and start_idx is None:
                start_idx = i
            if clo <= hi <= chi:
                end_idx = i + 1  # exclusive
        if start_idx is None or end_idx is None:
            return None
        if end_idx <= start_idx:
            return (start_idx, start_idx + 1)
        return (start_idx, end_idx)

    # 1. List of column labels
    spans = item.get("columns")
    if isinstance(spans, list) and spans:
        indices = [_lookup_label(s) for s in spans]
        indices = [i for i in indices if i is not None]
        if indices:
            return (min(indices), max(indices) + 1)

    # 2. Single column label
    col_label = item.get("column")
    if col_label:
        i = _lookup_label(col_label)
        if i is not None:
            return (i, i + 1)

    # 3. start_week / end_week numeric
    sw = item.get("start_week")
    ew = item.get("end_week")
    try:
        if sw is not None and ew is None:
            ew = sw
        if ew is not None and sw is None:
            sw = ew
        if sw is not None and ew is not None:
            mapped = _range_from_numeric(int(sw), int(ew))
            if mapped is not None:
                return mapped
    except (TypeError, ValueError):
        pass

    # 4. Parse a range out of label_range / bar_text / sublabel
    for field in ("label_range", "bar_text", "sublabel"):
        rng = _parse_range(item.get(field))
        if rng is not None:
            mapped = _range_from_numeric(*rng)
            if mapped is not None:
                return mapped

    # 5. Explicit integer indices (backward compat)
    s = item.get("start")
    e = item.get("end")
    if isinstance(s, int) and isinstance(e, int) and 0 <= s < num_cols:
        e_clamped = max(s + 1, min(e, num_cols))
        return (s, e_clamped)

    return None


def build_timeline_on_slide(slide, title, items, columns, slide_width=None, slide_height=None):
    """
    Draw a gantt/timeline chart directly on an existing slide.

    Args:
        slide: pptx slide object
        title: chart title string
        items: list of dicts. Supported shapes (first match wins):
            {"label": "Phase 1", "column": "Week 9-12", ...}
            {"label": "Phase 1", "columns": ["Week 9-12", "Week 13-14"], ...}
            {"label": "Phase 1", "start_week": 9, "end_week": 12, ...}
            {"label": "Phase 1", "label_range": "Week 9-12", ...}
            {"label": "Phase 1", "start": 2, "end": 3, ...}  (backward compat)
            Plus optional "sublabel", "color_index", "bar_text".
        columns: list of column header strings, e.g. ["Month 1", "Month 2", ...]
        slide_width: EMU (optional, defaults to 13.33")
        slide_height: EMU (optional, defaults to 7.5")
    """
    sw = slide_width or Inches(13.33)
    sh = slide_height or Inches(7.5)

    if not columns:
        columns = [f"Phase {i+1}" for i in range(6)]
    if not items:
        return

    num_cols = len(columns)
    num_rows = len(items)

    # Pre-parse each column label for an embedded numeric range so we can
    # robustly map "Week 9-12"-style phase data to the right column AND size
    # each column proportional to the time it represents.
    col_ranges = [_parse_range(c) for c in columns]

    # Layout constants
    margin_left = Inches(0.5)
    margin_top = Inches(0.4)
    label_width = Inches(2.0)
    chart_left = margin_left + label_width
    chart_width = sw - chart_left - Inches(0.5)

    # Per-column widths + cumulative left-edge offsets. Proportional when every
    # label carries a range (e.g. "Week 1-2" → 2 units, "Week 3-8" → 6 units);
    # equal widths as a fallback.
    col_widths, col_offsets = _compute_column_layout(col_ranges, int(chart_width))

    header_height = Inches(0.45)
    row_height = Inches(0.7)
    bar_height = Inches(0.38)

    title_height = Inches(0.7)

    # Title
    _add_text_shape(slide, margin_left, margin_top, sw - Inches(1), title_height,
                    title, size=22, color=RGBColor(0x33, 0x33, 0x33), bold=True)

    grid_top = margin_top + title_height + Inches(0.1)

    # Column headers
    for j, col_name in enumerate(columns):
        x = chart_left + col_offsets[j]
        w = col_widths[j]
        # Alternating column backgrounds
        bg_color = WHITE if j % 2 == 0 else LIGHT_GRAY
        total_grid_h = header_height + num_rows * row_height
        _add_rect(slide, x, grid_top, w, total_grid_h, bg_color, f"ColBg_{j}")

        # Header text
        _add_text_shape(slide, x, grid_top, w, header_height,
                        col_name, size=9, color=DARK_GRAY, bold=True, align=PP_ALIGN.CENTER)

    # Header underline
    _add_rect(slide, chart_left, grid_top + header_height - Inches(0.02),
              chart_width, Inches(0.02), MID_GRAY, "HeaderLine")

    # Label column header
    _add_text_shape(slide, margin_left, grid_top, label_width, header_height,
                    "", size=9, color=DARK_GRAY, bold=True)

    # Rows
    for i, item in enumerate(items):
        y = grid_top + header_height + i * row_height
        label = item.get("label", f"Item {i+1}")
        sublabel = item.get("sublabel", "")

        # Resolve (start, end) from any supported input format. Falls back to a
        # 1-column slot if nothing matches, so the chart always renders.
        mapping = _map_item_to_columns(item, columns, col_ranges)
        if mapping is None:
            start_raw = item.get("start", min(i, max(0, num_cols - 1)))
            end_raw = item.get("end", start_raw + 1)
            try:
                start = max(0, min(int(start_raw), num_cols - 1))
                end = max(start + 1, min(int(end_raw), num_cols))
            except (TypeError, ValueError):
                start, end = i % num_cols, (i % num_cols) + 1
            logger.warning(
                "build_timeline_on_slide: could not map item %r to a column; "
                "falling back to start=%d end=%d. Pass `column`/`start_week`/"
                "`end_week`/`label_range` for reliable mapping.",
                label, start, end,
            )
        else:
            start, end = mapping

        color_idx = item.get("color_index", i % len(CHART_COLORS))
        bar_color = CHART_COLORS[color_idx % len(CHART_COLORS)]

        # Row separator line
        _add_rect(slide, margin_left, y, sw - Inches(1), Inches(0.01),
                  RGBColor(0xE8, 0xE8, 0xE8), f"RowLine_{i}")

        # Label
        _add_text_shape(slide, margin_left, y + Inches(0.08), label_width, Inches(0.28),
                        label, size=10, color=RGBColor(0x33, 0x33, 0x33))
        if sublabel:
            _add_text_shape(slide, margin_left, y + Inches(0.33), label_width, Inches(0.22),
                            sublabel, size=8, color=DARK_GRAY)

        # Gantt bar — use cumulative offsets so bars spanning columns of
        # unequal width land in the correct pixel range.
        bar_left = chart_left + col_offsets[start] + Inches(0.05)
        bar_width = (col_offsets[end] - col_offsets[start]) - Inches(0.1)
        if bar_width < Inches(0.3):
            bar_width = Inches(0.3)
        bar_y = y + (row_height - bar_height) / 2

        bar = _add_rounded_rect(slide, bar_left, bar_y, bar_width, bar_height,
                                bar_color, f"Bar_{i}")

        # Bar label text
        bar_text = item.get("bar_text", label)
        tb = slide.shapes.add_textbox(bar_left, bar_y, bar_width, bar_height)
        tf = tb.text_frame
        tf.word_wrap = False
        p = tf.paragraphs[0]
        p.text = bar_text
        p.font.size = Pt(9)
        p.font.color.rgb = WHITE
        p.font.bold = True
        p.font.name = FONT
        p.alignment = PP_ALIGN.CENTER
        tb.name = f"BarText_{i}"


def build_process_flow_on_slide(slide, title, steps, slide_width=None, slide_height=None):
    """
    Draw a horizontal process flow diagram on an existing slide.

    Args:
        slide: pptx slide object
        title: chart title string
        steps: list of dicts:
            {"number": "01", "title": "Plan", "description": "Define scope and goals"}
    """
    sw = slide_width or Inches(13.33)
    sh = slide_height or Inches(7.5)

    if not steps:
        return

    num_steps = len(steps)
    margin_left = Inches(0.6)
    margin_top = Inches(0.4)
    title_height = Inches(0.7)

    # Title
    _add_text_shape(slide, margin_left, margin_top, sw - Inches(1.2), title_height,
                    title, size=22, color=RGBColor(0x33, 0x33, 0x33), bold=True)

    flow_top = margin_top + title_height + Inches(0.5)
    usable_width = sw - 2 * margin_left
    step_width = int(usable_width / num_steps)
    circle_size = Inches(0.9)
    arrow_width = Inches(0.4)

    for i, step in enumerate(steps):
        x_center = margin_left + i * step_width + step_width // 2

        number = step.get("number", str(i + 1))
        step_title = step.get("title", f"Step {i+1}")
        desc = step.get("description", "")
        color_idx = i % len(CHART_COLORS)
        step_color = CHART_COLORS[color_idx]

        # Circle with number
        circle_left = x_center - circle_size // 2
        circle = slide.shapes.add_shape(
            MSO_SHAPE.OVAL, circle_left, flow_top, circle_size, circle_size)
        circle.fill.solid()
        circle.fill.fore_color.rgb = step_color
        circle.line.fill.background()
        circle.name = f"StepCircle_{i}"

        # Number inside circle
        tb = slide.shapes.add_textbox(circle_left, flow_top, circle_size, circle_size)
        tf = tb.text_frame
        p = tf.paragraphs[0]
        p.text = number
        p.font.size = Pt(18)
        p.font.color.rgb = WHITE
        p.font.bold = True
        p.font.name = FONT
        p.alignment = PP_ALIGN.CENTER
        tb.name = f"StepNum_{i}"

        # Step title below circle
        title_top = flow_top + circle_size + Inches(0.2)
        _add_text_shape(slide, x_center - step_width // 2 + Inches(0.1), title_top,
                        step_width - Inches(0.2), Inches(0.4),
                        step_title, size=12, color=RGBColor(0x33, 0x33, 0x33),
                        bold=True, align=PP_ALIGN.CENTER)

        # Description below title
        desc_top = title_top + Inches(0.4)
        _add_text_shape(slide, x_center - step_width // 2 + Inches(0.15), desc_top,
                        step_width - Inches(0.3), Inches(1.2),
                        desc, size=9, color=DARK_GRAY, align=PP_ALIGN.CENTER)

        # Arrow between steps (except after last)
        if i < num_steps - 1:
            arrow_left = x_center + circle_size // 2 + Inches(0.05)
            arrow_y = flow_top + circle_size // 2 - Inches(0.1)
            arrow = slide.shapes.add_shape(
                MSO_SHAPE.RIGHT_ARROW, arrow_left, arrow_y,
                step_width - circle_size - Inches(0.15), Inches(0.2))
            arrow.fill.solid()
            arrow.fill.fore_color.rgb = MID_GRAY
            arrow.line.fill.background()
            arrow.name = f"Arrow_{i}"
