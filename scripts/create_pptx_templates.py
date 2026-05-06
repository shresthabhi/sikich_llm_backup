"""
Build two polished Sikich-branded PPTX templates (dark + light) from the .potx branding file.

Each template has 11 slide types with:
- Real visual design from the .potx layouts (backgrounds, logos, decorative elements)
- Properly named shapes so the AI template detector can map content
- Styled tables, multi-column layouts, metric cards
- Meaningful sample content showing each slide's purpose
"""

import os
import shutil
import tempfile
import zipfile
from copy import deepcopy

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

# ── Paths ────────────────────────────────────────────────────────────
POTX_PATH = '/Users/abhinavshresth/Documents/Personal/Boston University/Courses/DBI/Sikich/Sikich Build a Deck Branding (confidential).potx'
OUTPUT_DIR = '/Users/abhinavshresth/Documents/Personal/Boston University/Courses/DBI/Sikich/Project_v1/templates/pptx_templates'

# ── Sikich Brand Colors ──────────────────────────────────────────────
DARK_BG      = RGBColor(0x1B, 0x1B, 0x1B)
WHITE        = RGBColor(0xFF, 0xFF, 0xFF)
OFF_WHITE    = RGBColor(0xF6, 0xF3, 0xF0)
BLACK        = RGBColor(0x00, 0x00, 0x00)
GRAY         = RGBColor(0x54, 0x56, 0x59)
WARM_GRAY    = RGBColor(0x6D, 0x6E, 0x71)
DEEP_GREEN   = RGBColor(0x12, 0x4E, 0x30)
TEAL_MINT    = RGBColor(0x73, 0xF1, 0xDD)
NEON_YELLOW  = RGBColor(0xE3, 0xFA, 0x43)
DARK_TEAL    = RGBColor(0x24, 0x69, 0x6B)

FONT = "Calibri"

# ── Slide width/height (16:9) ────────────────────────────────────────
SW = Inches(13.33)
SH = Inches(7.5)


# =====================================================================
# HELPER FUNCTIONS
# =====================================================================

def convert_potx_to_pptx(potx_path):
    """Patch .potx content type → .pptx so python-pptx opens it."""
    tmp = tempfile.mktemp(suffix='.pptx')
    with zipfile.ZipFile(potx_path, 'r') as zin, zipfile.ZipFile(tmp, 'w') as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == '[Content_Types].xml':
                data = data.replace(
                    b'template.main+xml',
                    b'presentation.main+xml',
                )
            zout.writestr(item, data)
    return tmp


def delete_existing_slides(prs):
    """Remove all pre-existing slides, keep layouts/masters."""
    nsmap = {'p': 'http://schemas.openxmlformats.org/presentationml/2006/main'}
    sldIdLst = prs.part._element.find('.//p:sldIdLst', nsmap)
    if sldIdLst is not None:
        for sldId in list(sldIdLst):
            sldIdLst.remove(sldId)
    for rel in list(prs.part.rels.values()):
        if "slide" in rel.reltype and "slideLayout" not in rel.reltype and "slideMaster" not in rel.reltype:
            prs.part.drop_rel(rel.rId)


def _tb(slide, left, top, width, height, name, text, size=14,
        color=WHITE, bold=False, align=PP_ALIGN.LEFT, font=FONT):
    """Add a named text box with styled text."""
    tb = slide.shapes.add_textbox(left, top, width, height)
    tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(size)
    p.font.color.rgb = color
    p.font.name = font
    p.font.bold = bold
    p.alignment = align
    return tb


def _multi_para(tb, lines, size=14, color=WHITE, bold_first=False, font=FONT):
    """Replace text frame content with multiple paragraphs."""
    tf = tb.text_frame
    tf.clear()
    for i, line in enumerate(lines):
        p = tf.add_paragraph() if i > 0 else tf.paragraphs[0]
        p.text = line
        p.font.size = Pt(size)
        p.font.color.rgb = color
        p.font.name = font
        p.font.bold = (bold_first and i == 0)
        p.space_after = Pt(4)


def _rect(slide, left, top, w, h, fill, name="Rect"):
    """Add a filled rectangle."""
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, w, h)
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    s.name = name
    return s


def _table(slide, left, top, w, h, rows, cols, name,
           hdr_bg=DEEP_GREEN, hdr_fg=WHITE, cell_fg=BLACK, cell_bg=None,
           headers=None, data=None):
    """Add a styled table."""
    ts = slide.shapes.add_table(rows, cols, left, top, w, h)
    ts.name = name
    tbl = ts.table

    for j in range(cols):
        cell = tbl.cell(0, j)
        cell.text = headers[j] if headers and j < len(headers) else f"Column {j+1}"
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(11)
            p.font.color.rgb = hdr_fg
            p.font.bold = True
            p.font.name = FONT
        cell.fill.solid()
        cell.fill.fore_color.rgb = hdr_bg

    for i in range(1, rows):
        for j in range(cols):
            cell = tbl.cell(i, j)
            if data and i-1 < len(data) and j < len(data[i-1]):
                cell.text = str(data[i-1][j])
            else:
                cell.text = ""
            for p in cell.text_frame.paragraphs:
                p.font.size = Pt(10)
                p.font.color.rgb = cell_fg
                p.font.name = FONT
            if cell_bg:
                cell.fill.solid()
                cell.fill.fore_color.rgb = cell_bg
    return ts


def _fill_placeholder(slide, idx, text, size=None, color=None, bold=None):
    """Fill a specific placeholder by index, if it exists."""
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            ph.text = text
            if size or color or bold is not None:
                for p in ph.text_frame.paragraphs:
                    if size:
                        p.font.size = Pt(size)
                    if color:
                        p.font.color.rgb = color
                    if bold is not None:
                        p.font.bold = bold
            return ph
    return None


def _rename_placeholder(slide, idx, new_name):
    """Rename a placeholder by index."""
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            ph.name = new_name
            return ph
    return None


# =====================================================================
# SLIDE BUILDERS — each takes a slide (already created from layout)
# and adds/configures content with proper naming
# =====================================================================

def build_title_slide(slide, variant):
    """Slide 0: Title cover."""
    tc = WHITE if variant == "dark" else BLACK
    sc = RGBColor(0xB0, 0xB0, 0xB0) if variant == "dark" else GRAY

    # Rename and fill placeholders from the layout
    _rename_placeholder(slide, 0, "Title")
    _rename_placeholder(slide, 1, "Subtitle")
    _fill_placeholder(slide, 0, "Implementation Guide", color=tc, size=36, bold=True)
    _fill_placeholder(slide, 1, "Streamlining Operations & Driving Growth", color=sc, size=18)

    # Date and presenter placeholders (indices vary per layout)
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        name = ph.name.lower()
        if "date" in name or idx == 10:
            ph.name = "Date"
            ph.text = "Q2 2026"
        elif "footer" in name or "present" in name or idx == 12:
            ph.name = "Presenter"
            ph.text = "Your Name | Your Title"


def _find_body_placeholder(slide):
    """Find the main body/content placeholder (not title, date, number, footer)."""
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx not in (0, 10, 11, 12):
            return ph
    return None


def build_toc_slide(slide, variant):
    """Slide 1: Table of Contents / Agenda."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x44, 0x44, 0x44)
    accent = TEAL_MINT if variant == "dark" else DEEP_GREEN

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Agenda", color=tc, size=32, bold=True)

    body = _find_body_placeholder(slide)
    if body:
        body.name = "AgendaItems"
        _multi_para(body, [
            "01  Project Overview & Objectives",
            "02  Current State Assessment",
            "03  Implementation Roadmap",
            "04  Resource Requirements & Timeline",
            "05  Risk Analysis & Mitigation",
            "06  Budget & Cost Breakdown",
            "07  Next Steps & Action Items",
        ], size=16, color=bc)


def build_bullet_slide(slide, variant):
    """Slide 2: Single-column bullet content."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Key Findings", color=tc, size=28, bold=True)

    body = _find_body_placeholder(slide)
    if body:
        body.name = "BulletPoints"
        _multi_para(body, [
            "Current system handles 85% of daily transactions with manual intervention",
            "Data migration requires mapping across 12 legacy databases",
            "User adoption rates improve 40% with structured training programs",
            "Integration with existing ERP reduces processing time by 60%",
            "Phased rollout minimizes operational disruption across departments",
        ], size=15, color=bc)


def build_bullet_decorated_slide(slide, variant):
    """Slide 3: Bullet content with decorative elements (dither layout)."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Implementation Approach", color=tc, size=28, bold=True)

    body = _find_body_placeholder(slide)
    if body:
        body.name = "BulletPoints"
        _multi_para(body, [
            "Phase 1: Discovery & Planning (Weeks 1-4)",
            "  - Stakeholder interviews and requirements gathering",
            "  - Current state documentation and gap analysis",
            "",
            "Phase 2: Configuration & Development (Weeks 5-12)",
            "  - System configuration and workflow automation",
            "  - Custom integration development and testing",
            "",
            "Phase 3: Training & Go-Live (Weeks 13-16)",
            "  - User acceptance testing and training sessions",
            "  - Staged deployment with rollback procedures",
        ], size=14, color=bc)


def build_content_image_slide(slide, variant):
    """Slide 4: Content + Image split."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Solution Architecture", color=tc, size=28, bold=True)

    # Body placeholder
    body = _find_body_placeholder(slide)
    if body:
        body.name = "ContentBody"
        _multi_para(body, [
            "Cloud-native architecture ensures scalability",
            "API-first design enables seamless integration",
            "Role-based access control for security compliance",
            "Real-time dashboards for operational visibility",
            "Automated backup and disaster recovery",
        ], size=14, color=bc)

    # Picture placeholder — rename it
    for ph in slide.placeholders:
        if ph.placeholder_format.idx >= 14 or "picture" in ph.name.lower():
            ph.name = "ImageArea"
            break


def build_four_column_slide(slide, variant):
    """Slide 5: 4-column layout."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)
    accent = TEAL_MINT if variant == "dark" else DEEP_GREEN

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Service Offerings", color=tc, size=28, bold=True)

    # The 4-column layout has multiple body placeholders (indices 13, 14, 15, 16 or similar)
    column_content = [
        ("Column1", "Discovery", "Requirements gathering\nStakeholder alignment\nGap analysis\nRoadmap planning"),
        ("Column2", "Build", "System configuration\nCustom development\nIntegration setup\nData migration"),
        ("Column3", "Launch", "UAT testing\nUser training\nStaged rollout\nGo-live support"),
        ("Column4", "Optimize", "Performance tuning\nProcess refinement\nAdvanced analytics\nOngoing support"),
    ]

    col_idx = 0
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx == 0 or idx in (10, 11, 12):  # skip title, date, number, footer
            continue
        if col_idx < len(column_content):
            name, header, body_text = column_content[col_idx]
            ph.name = name
            _multi_para(ph, [header, "", *body_text.split("\n")],
                       size=12, color=bc, bold_first=True)
            # Make header line accent color
            if ph.text_frame.paragraphs:
                ph.text_frame.paragraphs[0].font.color.rgb = accent
                ph.text_frame.paragraphs[0].font.size = Pt(16)
            col_idx += 1


def build_two_column_slide(slide, variant):
    """Slide 6: 2-column content."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Current State vs. Future State", color=tc, size=28, bold=True)

    col_idx = 0
    col_content = [
        ("LeftColumn", [
            "Current Challenges",
            "",
            "Manual data entry across systems",
            "Limited reporting capabilities",
            "Siloed departmental workflows",
            "Inconsistent customer experience",
            "High operational overhead",
        ]),
        ("RightColumn", [
            "Future Benefits",
            "",
            "Automated cross-system workflows",
            "Real-time analytics dashboards",
            "Unified collaboration platform",
            "Consistent omnichannel experience",
            "40-60% reduction in manual effort",
        ]),
    ]

    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx == 0 or idx in (10, 11, 12):
            continue
        if col_idx < len(col_content):
            name, lines = col_content[col_idx]
            ph.name = name
            accent = TEAL_MINT if variant == "dark" else DEEP_GREEN
            _multi_para(ph, lines, size=14, color=bc, bold_first=True)
            if ph.text_frame.paragraphs:
                ph.text_frame.paragraphs[0].font.color.rgb = accent
                ph.text_frame.paragraphs[0].font.size = Pt(18)
            col_idx += 1


def build_table_slide(slide, variant):
    """Slide 7: Data table (charts layout repurposed — add a real table)."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Budget Breakdown", color=tc, size=28, bold=True)

    # Clear the body placeholder to make room for the table
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx not in (0, 10, 11, 12):
            ph.text = ""  # clear it

    # Add a styled table
    cell_bg = RGBColor(0x22, 0x22, 0x22) if variant == "dark" else None
    _table(
        slide,
        left=Inches(0.8), top=Inches(1.6), w=Inches(11.5), h=Inches(4.8),
        rows=7, cols=4, name="DataTable",
        hdr_bg=DEEP_GREEN, hdr_fg=WHITE, cell_fg=bc, cell_bg=cell_bg,
        headers=["Category", "Phase 1", "Phase 2", "Total"],
        data=[
            ["Project Management", "$15,000", "$10,000", "$25,000"],
            ["Development & Config", "$45,000", "$30,000", "$75,000"],
            ["Data Migration", "$20,000", "$5,000", "$25,000"],
            ["Training & Enablement", "$5,000", "$15,000", "$20,000"],
            ["Testing & QA", "$10,000", "$10,000", "$20,000"],
            ["Total", "$95,000", "$70,000", "$165,000"],
        ],
    )


def build_metrics_slide(slide, variant):
    """Slide 8: Key Metrics — built on a content layout with added metric cards."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)
    accent = TEAL_MINT if variant == "dark" else DEEP_GREEN
    card_bg = RGBColor(0x28, 0x28, 0x28) if variant == "dark" else OFF_WHITE

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Expected Outcomes", color=tc, size=28, bold=True)

    # Clear body placeholder
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx not in (0, 10, 11, 12):
            ph.text = ""

    # Add 4 metric cards
    metrics = [
        ("60%", "Faster Processing", "Automated workflows reduce manual processing time"),
        ("$2.4M", "Annual Savings", "Cost reduction through operational efficiency gains"),
        ("95%", "User Adoption", "Achieved through structured training and change management"),
        ("3x", "ROI in Year 1", "Return on investment driven by productivity improvements"),
    ]

    card_w = Inches(2.7)
    card_h = Inches(3.8)
    start_x = Inches(0.6)
    gap = Inches(0.24)
    y = Inches(1.8)

    for i, (value, label, desc) in enumerate(metrics):
        x = start_x + i * (card_w + gap)

        _rect(slide, x, y, card_w, card_h, card_bg, f"MetricCard{i+1}")
        _tb(slide, x + Inches(0.15), y + Inches(0.5), card_w - Inches(0.3), Inches(0.9),
            f"MetricValue{i+1}", value, size=38, color=accent, bold=True, align=PP_ALIGN.CENTER)
        _tb(slide, x + Inches(0.15), y + Inches(1.5), card_w - Inches(0.3), Inches(0.6),
            f"MetricLabel{i+1}", label, size=14, color=tc, bold=True, align=PP_ALIGN.CENTER)
        _tb(slide, x + Inches(0.15), y + Inches(2.3), card_w - Inches(0.3), Inches(1.2),
            f"MetricDesc{i+1}", desc, size=11, color=WARM_GRAY, align=PP_ALIGN.CENTER)


def build_comparison_slide(slide, variant):
    """Slide 9: Comparison — repurpose 2-col layout with styled panels."""
    tc = WHITE if variant == "dark" else BLACK
    bc = RGBColor(0xD0, 0xD0, 0xD0) if variant == "dark" else RGBColor(0x33, 0x33, 0x33)
    accent = TEAL_MINT if variant == "dark" else DEEP_GREEN

    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Platform Comparison", color=tc, size=28, bold=True)

    # Clear body to add our own table
    for ph in slide.placeholders:
        idx = ph.placeholder_format.idx
        if idx not in (0, 10, 11, 12):
            ph.text = ""

    cell_bg = RGBColor(0x22, 0x22, 0x22) if variant == "dark" else None
    _table(
        slide,
        left=Inches(0.8), top=Inches(1.6), w=Inches(11.5), h=Inches(4.8),
        rows=7, cols=4, name="ComparisonTable",
        hdr_bg=DEEP_GREEN, hdr_fg=WHITE, cell_fg=bc, cell_bg=cell_bg,
        headers=["Feature", "Option A", "Option B", "Recommendation"],
        data=[
            ["Cloud Hosting", "Yes", "Yes", "Both equivalent"],
            ["API Integrations", "50+ native", "20+ native", "Option A"],
            ["Custom Workflows", "Drag & drop", "Code-based", "Option A"],
            ["Reporting", "Basic", "Advanced", "Option B"],
            ["Pricing (Annual)", "$48,000", "$62,000", "Option A"],
            ["Implementation Time", "12 weeks", "16 weeks", "Option A"],
        ],
    )


def build_closing_slide(slide, variant):
    """Slide 10: Thank You / Closing."""
    tc = WHITE if variant == "dark" else BLACK
    sc = RGBColor(0xB0, 0xB0, 0xB0) if variant == "dark" else GRAY

    # The Thank You layout usually has just a title
    _rename_placeholder(slide, 0, "Title")
    _fill_placeholder(slide, 0, "Thank You", color=tc, size=44, bold=True)

    # Add contact info below
    _tb(slide, Inches(1), Inches(4.5), Inches(11), Inches(0.6),
        "ContactLine", "Questions? Reach out to discuss next steps.",
        size=18, color=sc, align=PP_ALIGN.CENTER)
    _tb(slide, Inches(1), Inches(5.3), Inches(11), Inches(0.5),
        "ContactEmail", "info@sikich.com  |  www.sikich.com",
        size=14, color=sc, align=PP_ALIGN.CENTER)


# =====================================================================
# TEMPLATE ASSEMBLY
# =====================================================================

# Layout indices in the .potx (verified):
DARK_CONFIG = [
    (0,  "Title Dark 01",              build_title_slide),
    (18, "TOC Dark",                   build_toc_slide),
    (23, "Dark Content 01",            build_bullet_slide),
    (24, "Dark Content 01 Dither",     build_bullet_decorated_slide),
    (51, "Dark Content 02 - Image",    build_content_image_slide),
    (59, "Dark Content 10 - 4 Columns", build_four_column_slide),
    (71, "Dark Content 17 - 2 Cols",   build_two_column_slide),
    (85, "Dark Content and Charts 1",  build_table_slide),
    (23, "Dark Content 01",            build_metrics_slide),      # reuse layout for metrics
    (85, "Dark Content and Charts 1",  build_comparison_slide),   # reuse layout for comparison
    (87, "Thank You Dark",             build_closing_slide),
]

LIGHT_CONFIG = [
    (4,  "Title White 01",              build_title_slide),
    (17, "TOC Light",                   build_toc_slide),
    (21, "Light Content 01",            build_bullet_slide),
    (22, "Light Content 01 Dither",     build_bullet_decorated_slide),
    (50, "Light Content 02 - Image",    build_content_image_slide),
    (58, "Light Content 10 - 4 Columns", build_four_column_slide),
    (70, "Light Content 17 - 2 Cols",   build_two_column_slide),
    (84, "Light Content and Charts 1",  build_table_slide),
    (21, "Light Content 01",            build_metrics_slide),
    (84, "Light Content and Charts 1",  build_comparison_slide),
    (86, "Thank You Light",             build_closing_slide),
]


def build_template(source_pptx_path, config, variant, output_name):
    """Build a complete template from the .potx layouts."""
    prs = Presentation(source_pptx_path)
    print(f"\n{'='*60}")
    print(f"Building: {output_name} ({variant} theme)")
    print(f"Source: {len(prs.slide_layouts)} layouts, {len(prs.slides)} existing slides")

    # Remove all pre-existing slides
    delete_existing_slides(prs)
    print(f"Cleared existing slides → {len(prs.slides)} remain")

    for layout_idx, layout_name, builder_fn in config:
        if layout_idx >= len(prs.slide_layouts):
            print(f"  [SKIP] Layout {layout_idx} out of range")
            continue

        layout = prs.slide_layouts[layout_idx]
        actual = layout.name
        print(f"  [{layout_idx}] {actual} → {builder_fn.__name__}")

        slide = prs.slides.add_slide(layout)
        try:
            builder_fn(slide, variant)
        except Exception as e:
            print(f"    ERROR in builder: {e}")

    out_path = os.path.join(OUTPUT_DIR, output_name)
    prs.save(out_path)
    print(f"\nSaved: {out_path} ({len(prs.slides)} slides)")
    return out_path


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("Converting .potx → temporary .pptx...")
    tmp = convert_potx_to_pptx(POTX_PATH)

    try:
        build_template(tmp, DARK_CONFIG, "dark", "sikich_dark.pptx")
        build_template(tmp, LIGHT_CONFIG, "light", "sikich_light.pptx")
    finally:
        os.unlink(tmp)

    print(f"\n{'='*60}")
    print("DONE! Templates created:")
    print(f"  {OUTPUT_DIR}/sikich_dark.pptx  (11 slides)")
    print(f"  {OUTPUT_DIR}/sikich_light.pptx (11 slides)")
    print()
    print("Slide types:")
    print("   0: Title / Cover")
    print("   1: Agenda / TOC")
    print("   2: Bullet Content")
    print("   3: Bullet Content (decorated)")
    print("   4: Content + Image")
    print("   5: Four-Column Layout")
    print("   6: Two-Column Comparison")
    print("   7: Data Table")
    print("   8: Key Metrics / KPI Cards")
    print("   9: Comparison Table")
    print("  10: Thank You / Closing")


if __name__ == "__main__":
    main()
