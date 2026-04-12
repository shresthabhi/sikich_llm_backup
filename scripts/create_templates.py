"""Generate two Sikich-branded PPTX templates (dark + light) for the PPT generator."""

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
import os

# ── Sikich Brand Colors ──────────────────────────────────────────────
DARK_BG = RGBColor(0x1B, 0x1B, 0x1B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
OFF_WHITE = RGBColor(0xF6, 0xF3, 0xF0)
BLACK = RGBColor(0x00, 0x00, 0x00)
GRAY = RGBColor(0x54, 0x56, 0x59)
WARM_GRAY = RGBColor(0x6D, 0x6E, 0x71)
DEEP_GREEN = RGBColor(0x12, 0x4E, 0x30)
TEAL_MINT = RGBColor(0x73, 0xF1, 0xDD)
NEON_YELLOW = RGBColor(0xE3, 0xFA, 0x43)
DARK_TEAL = RGBColor(0x24, 0x69, 0x6B)
LIGHT_GRAY_BG = RGBColor(0xF0, 0xF0, 0xF0)

FONT = "Calibri"
HEADING_FONT = "Calibri"

SLIDE_W = Inches(13.33)
SLIDE_H = Inches(7.5)


def _set_bg(slide, color):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_rect(slide, left, top, width, height, fill_color, name="Rect"):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    shape.line.fill.background()
    shape.name = name
    return shape


def _add_textbox(slide, left, top, width, height, name, text="",
                 font_size=14, font_color=WHITE, bold=False,
                 alignment=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None

    # Set vertical anchor
    try:
        tf.paragraphs[0].alignment = alignment
    except:
        pass

    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.color.rgb = font_color
    p.font.name = FONT
    p.font.bold = bold
    p.alignment = alignment

    return tb


def _add_table(slide, left, top, width, height, rows, cols, name,
               header_bg=DEEP_GREEN, header_fg=WHITE, cell_fg=BLACK, cell_bg=None):
    table_shape = slide.shapes.add_table(rows, cols, left, top, width, height)
    table_shape.name = name
    table = table_shape.table

    # Style header row
    for j in range(cols):
        cell = table.cell(0, j)
        cell.text = f"Header {j+1}"
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(11)
            p.font.color.rgb = header_fg
            p.font.bold = True
            p.font.name = FONT
        fill = cell.fill
        fill.solid()
        fill.fore_color.rgb = header_bg

    # Style data rows
    for i in range(1, rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = f"Data {i},{j+1}"
            for p in cell.text_frame.paragraphs:
                p.font.size = Pt(10)
                p.font.color.rgb = cell_fg
                p.font.name = FONT
            if cell_bg:
                fill = cell.fill
                fill.solid()
                fill.fore_color.rgb = cell_bg

    return table_shape


# ===================================================================
# SLIDE BUILDERS
# ===================================================================

def add_title_slide(prs, bg, title_color, subtitle_color, accent_color):
    """Slide 0: Title/cover slide."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    _set_bg(slide, bg)

    # Accent bar at top
    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.15), accent_color, "AccentBar")

    # Title
    _add_textbox(slide, Inches(0.8), Inches(2.0), Inches(11.5), Inches(1.5),
                 "Title", "Presentation Title",
                 font_size=40, font_color=title_color, bold=True,
                 alignment=PP_ALIGN.LEFT)

    # Subtitle
    _add_textbox(slide, Inches(0.8), Inches(3.6), Inches(8), Inches(0.8),
                 "Subtitle", "Subtitle or tagline goes here",
                 font_size=20, font_color=subtitle_color,
                 alignment=PP_ALIGN.LEFT)

    # Date
    _add_textbox(slide, Inches(0.8), Inches(5.5), Inches(4), Inches(0.5),
                 "Date", "April 2026",
                 font_size=14, font_color=subtitle_color)

    # Presenter
    _add_textbox(slide, Inches(0.8), Inches(6.0), Inches(4), Inches(0.5),
                 "Presenter", "Presenter Name | Role",
                 font_size=14, font_color=subtitle_color)

    # Bottom accent line
    _add_rect(slide, Inches(0.8), Inches(5.2), Inches(3), Inches(0.04), accent_color, "AccentLine")


def add_section_header(prs, bg, title_color, accent_color):
    """Slide 1: Section divider."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    # Large accent rectangle on left
    _add_rect(slide, Inches(0), Inches(0), Inches(0.4), SLIDE_H, accent_color, "SideBar")

    # Section number
    _add_textbox(slide, Inches(1.2), Inches(1.5), Inches(2), Inches(1.2),
                 "SectionNumber", "01",
                 font_size=60, font_color=accent_color, bold=True)

    # Section title
    _add_textbox(slide, Inches(1.2), Inches(3.0), Inches(10), Inches(1.5),
                 "Title", "Section Title",
                 font_size=36, font_color=title_color, bold=True)

    # Section subtitle
    _add_textbox(slide, Inches(1.2), Inches(4.6), Inches(8), Inches(0.8),
                 "Subtitle", "Brief description of this section",
                 font_size=16, font_color=title_color)


def add_bullet_slide(prs, bg, title_color, body_color, accent_color):
    """Slide 2: Single-column bullet content."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    # Accent bar at top
    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    # Title area
    _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(11.5), Inches(0.9),
                 "Title", "Slide Title",
                 font_size=28, font_color=title_color, bold=True)

    # Separator line
    _add_rect(slide, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03), accent_color, "Separator")

    # Body text area
    _add_textbox(slide, Inches(0.8), Inches(1.8), Inches(11.5), Inches(5.0),
                 "Body", "• First bullet point\n• Second bullet point\n• Third bullet point",
                 font_size=16, font_color=body_color)


def add_two_column_slide(prs, bg, title_color, body_color, accent_color):
    """Slide 3: Two-column content."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(11.5), Inches(0.9),
                 "Title", "Two Column Layout",
                 font_size=28, font_color=title_color, bold=True)

    _add_rect(slide, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03), accent_color, "Separator")

    # Left column
    _add_textbox(slide, Inches(0.8), Inches(1.8), Inches(5.5), Inches(5.0),
                 "LeftColumn", "• Left column content\n• Point two\n• Point three",
                 font_size=15, font_color=body_color)

    # Right column
    _add_textbox(slide, Inches(7.0), Inches(1.8), Inches(5.5), Inches(5.0),
                 "RightColumn", "• Right column content\n• Point two\n• Point three",
                 font_size=15, font_color=body_color)

    # Vertical divider
    _add_rect(slide, Inches(6.6), Inches(1.8), Inches(0.02), Inches(4.5),
              accent_color, "Divider")


def add_table_slide(prs, bg, title_color, body_color, accent_color,
                    header_bg=None, cell_bg=None):
    """Slide 4: Data table."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(11.5), Inches(0.9),
                 "Title", "Data Table",
                 font_size=28, font_color=title_color, bold=True)

    _add_rect(slide, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03), accent_color, "Separator")

    _add_table(slide, Inches(0.8), Inches(1.8), Inches(11.5), Inches(4.5),
               rows=5, cols=4, name="DataTable",
               header_bg=header_bg or accent_color,
               header_fg=WHITE, cell_fg=body_color, cell_bg=cell_bg)


def add_content_image_slide(prs, bg, title_color, body_color, accent_color, img_bg):
    """Slide 5: Content + image placeholder."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(5.5), Inches(0.9),
                 "Title", "Content with Visual",
                 font_size=28, font_color=title_color, bold=True)

    _add_rect(slide, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03), accent_color, "Separator")

    # Left: text content
    _add_textbox(slide, Inches(0.8), Inches(1.8), Inches(5.5), Inches(5.0),
                 "Body", "• Key point one\n• Key point two\n• Key point three\n• Key point four",
                 font_size=15, font_color=body_color)

    # Right: image placeholder (colored rectangle)
    img_rect = _add_rect(slide, Inches(7.0), Inches(1.0), Inches(5.5), Inches(5.5),
                         img_bg, "ImagePlaceholder")

    # "Image" label
    _add_textbox(slide, Inches(8.5), Inches(3.3), Inches(2.5), Inches(0.6),
                 "ImageLabel", "Image / Chart",
                 font_size=16, font_color=WARM_GRAY, alignment=PP_ALIGN.CENTER)


def add_metrics_slide(prs, bg, title_color, body_color, accent_color, card_bg):
    """Slide 6: Key metrics / KPI cards."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(11.5), Inches(0.9),
                 "Title", "Key Metrics",
                 font_size=28, font_color=title_color, bold=True)

    _add_rect(slide, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03), accent_color, "Separator")

    # 4 metric cards
    card_w = Inches(2.6)
    card_h = Inches(3.5)
    start_x = Inches(0.8)
    gap = Inches(0.33)
    y = Inches(2.0)

    for i in range(4):
        x = start_x + i * (card_w + gap)

        # Card background
        _add_rect(slide, x, y, card_w, card_h, card_bg, f"Card{i+1}")

        # Metric value
        _add_textbox(slide, x + Inches(0.2), y + Inches(0.4), card_w - Inches(0.4), Inches(1.0),
                     f"MetricValue{i+1}", f"${(i+1)*25}K",
                     font_size=36, font_color=accent_color, bold=True,
                     alignment=PP_ALIGN.CENTER)

        # Metric label
        _add_textbox(slide, x + Inches(0.2), y + Inches(1.5), card_w - Inches(0.4), Inches(0.6),
                     f"MetricLabel{i+1}", f"Metric {i+1}",
                     font_size=14, font_color=body_color,
                     alignment=PP_ALIGN.CENTER)

        # Metric description
        _add_textbox(slide, x + Inches(0.2), y + Inches(2.2), card_w - Inches(0.4), Inches(1.0),
                     f"MetricDesc{i+1}", "Brief description of this metric",
                     font_size=11, font_color=WARM_GRAY,
                     alignment=PP_ALIGN.CENTER)


def add_comparison_slide(prs, bg, title_color, body_color, accent_color, panel_bg):
    """Slide 7: Side-by-side comparison."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    _add_rect(slide, Inches(0), Inches(0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(11.5), Inches(0.9),
                 "Title", "Comparison",
                 font_size=28, font_color=title_color, bold=True)

    _add_rect(slide, Inches(0.8), Inches(1.4), Inches(2), Inches(0.03), accent_color, "Separator")

    # Left panel
    _add_rect(slide, Inches(0.8), Inches(1.8), Inches(5.5), Inches(5.0), panel_bg, "LeftPanel")
    _add_textbox(slide, Inches(1.0), Inches(2.0), Inches(5.0), Inches(0.6),
                 "LeftTitle", "Option A",
                 font_size=20, font_color=accent_color, bold=True,
                 alignment=PP_ALIGN.CENTER)
    _add_textbox(slide, Inches(1.0), Inches(2.8), Inches(5.0), Inches(3.5),
                 "LeftBody", "• Feature one\n• Feature two\n• Feature three",
                 font_size=14, font_color=body_color)

    # Right panel
    _add_rect(slide, Inches(7.0), Inches(1.8), Inches(5.5), Inches(5.0), panel_bg, "RightPanel")
    _add_textbox(slide, Inches(7.2), Inches(2.0), Inches(5.0), Inches(0.6),
                 "RightTitle", "Option B",
                 font_size=20, font_color=accent_color, bold=True,
                 alignment=PP_ALIGN.CENTER)
    _add_textbox(slide, Inches(7.2), Inches(2.8), Inches(5.0), Inches(3.5),
                 "RightBody", "• Feature one\n• Feature two\n• Feature three",
                 font_size=14, font_color=body_color)


def add_closing_slide(prs, bg, title_color, subtitle_color, accent_color):
    """Slide 8: Thank you / closing."""
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_bg(slide, bg)

    # Large accent bar
    _add_rect(slide, Inches(0), Inches(3.0), SLIDE_W, Inches(0.08), accent_color, "AccentBar")

    _add_textbox(slide, Inches(0.8), Inches(1.5), Inches(11.5), Inches(1.5),
                 "Title", "Thank You",
                 font_size=44, font_color=title_color, bold=True,
                 alignment=PP_ALIGN.CENTER)

    _add_textbox(slide, Inches(2), Inches(3.5), Inches(9), Inches(0.8),
                 "Subtitle", "Questions? Contact us at info@sikich.com",
                 font_size=18, font_color=subtitle_color,
                 alignment=PP_ALIGN.CENTER)

    _add_textbox(slide, Inches(4), Inches(5.0), Inches(5), Inches(0.5),
                 "ContactInfo", "www.sikich.com",
                 font_size=14, font_color=subtitle_color,
                 alignment=PP_ALIGN.CENTER)

    # Bottom accent
    _add_rect(slide, Inches(5.5), Inches(4.5), Inches(2), Inches(0.04), accent_color, "AccentLine")


# ===================================================================
# BUILD TEMPLATES
# ===================================================================

def build_template(variant="dark"):
    """Build a complete 9-slide template."""
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    if variant == "dark":
        bg = DARK_BG
        title_c = WHITE
        body_c = RGBColor(0xE0, 0xE0, 0xE0)
        subtitle_c = RGBColor(0xB0, 0xB0, 0xB0)
        accent = TEAL_MINT
        header_bg = DEEP_GREEN
        card_bg = RGBColor(0x2A, 0x2A, 0x2A)
        panel_bg = RGBColor(0x25, 0x25, 0x25)
        img_bg = RGBColor(0x30, 0x30, 0x30)
        table_cell_bg = RGBColor(0x22, 0x22, 0x22)
    else:
        bg = WHITE
        title_c = BLACK
        body_c = RGBColor(0x33, 0x33, 0x33)
        subtitle_c = GRAY
        accent = DEEP_GREEN
        header_bg = DEEP_GREEN
        card_bg = OFF_WHITE
        panel_bg = RGBColor(0xF5, 0xF5, 0xF5)
        img_bg = LIGHT_GRAY_BG
        table_cell_bg = None

    # 0: Title/Cover
    add_title_slide(prs, bg, title_c, subtitle_c, accent)

    # 1: Section Header
    add_section_header(prs, bg, title_c, accent)

    # 2: Bullet Content
    add_bullet_slide(prs, bg, title_c, body_c, accent)

    # 3: Two Column
    add_two_column_slide(prs, bg, title_c, body_c, accent)

    # 4: Data Table
    add_table_slide(prs, bg, title_c, body_c, accent, header_bg=header_bg, cell_bg=table_cell_bg)

    # 5: Content + Image
    add_content_image_slide(prs, bg, title_c, body_c, accent, img_bg)

    # 6: Key Metrics
    add_metrics_slide(prs, bg, title_c, body_c, accent, card_bg)

    # 7: Comparison
    add_comparison_slide(prs, bg, title_c, body_c, accent, panel_bg)

    # 8: Closing / Thank You
    add_closing_slide(prs, bg, title_c, subtitle_c, accent)

    return prs


if __name__ == "__main__":
    out_dir = os.path.join(os.path.dirname(__file__), "..", "templates", "pptx_templates")
    os.makedirs(out_dir, exist_ok=True)

    dark_path = os.path.join(out_dir, "sikich_dark.pptx")
    light_path = os.path.join(out_dir, "sikich_light.pptx")

    dark = build_template("dark")
    dark.save(dark_path)
    print(f"Dark template saved: {dark_path}")

    light = build_template("light")
    light.save(light_path)
    print(f"Light template saved: {light_path}")

    print("\nSlide types in each template:")
    print("  0: Title/Cover")
    print("  1: Section Header/Divider")
    print("  2: Bullet Content (single column)")
    print("  3: Two-Column Content")
    print("  4: Data Table")
    print("  5: Content + Image")
    print("  6: Key Metrics / KPI Cards")
    print("  7: Comparison (side-by-side)")
    print("  8: Closing / Thank You")
