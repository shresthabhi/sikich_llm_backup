"""Build visual charts (timeline/gantt, process flow) on PPTX slides using shapes."""

from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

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


def build_timeline_on_slide(slide, title, items, columns, slide_width=None, slide_height=None):
    """
    Draw a gantt/timeline chart directly on an existing slide.

    Args:
        slide: pptx slide object
        title: chart title string
        items: list of dicts:
            {"label": "Phase 1", "sublabel": "Planning", "start": 0, "end": 2, "color_index": 0}
            start/end are 0-based column indices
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

    # Layout constants
    margin_left = Inches(0.5)
    margin_top = Inches(0.4)
    label_width = Inches(2.0)
    chart_left = margin_left + label_width
    chart_width = sw - chart_left - Inches(0.5)
    col_width = int(chart_width / num_cols)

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
        x = chart_left + j * col_width
        # Alternating column backgrounds
        bg_color = WHITE if j % 2 == 0 else LIGHT_GRAY
        total_grid_h = header_height + num_rows * row_height
        _add_rect(slide, x, grid_top, col_width, total_grid_h, bg_color, f"ColBg_{j}")

        # Header text
        _add_text_shape(slide, x, grid_top, col_width, header_height,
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
        start = item.get("start", 0)
        end = item.get("end", start + 1)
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

        # Gantt bar
        bar_left = chart_left + start * col_width + Inches(0.05)
        bar_width = (end - start) * col_width - Inches(0.1)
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
