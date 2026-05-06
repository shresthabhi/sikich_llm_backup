"""Build a tiny synthetic PPTX on the fly for unit-testing PptxEngine.

Layout (3 slides):
    Slide 0: a top-level text box named "Title" with sample text.
    Slide 1: a GroupShape named "Group 24" containing 3 text boxes
             "Activity 1" / "Activity 2" / "Activity 3" with sample template text.
             This mirrors the "Key Activities" bug on the real 2c template.
    Slide 2: a 3-column x 3-row table named "MainTable" with sample header
             + 2 body rows.

This module is imported by tests/presentation/test_pptx_engine.py. Tests pass
the produced file to PptxEngine and verify behavior directly — no backend,
no LLM.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.util import Emu, Inches, Pt

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

NSMAP = {"p": P_NS, "a": A_NS}


def _el(tag: str, **attrs: str) -> etree._Element:
    """Create an lxml element in either the p: or a: namespace based on prefix."""
    if ":" in tag:
        prefix, local = tag.split(":")
        el = etree.SubElement  # placeholder
        ns = P_NS if prefix == "p" else A_NS
        return etree.Element(f"{{{ns}}}{local}")
    return etree.Element(tag)


def _make_group_xml(name: str, shape_id: int, off_x: int, off_y: int,
                    cx: int, cy: int, children: list[etree._Element]) -> etree._Element:
    """
    Build a <p:grpSp> element with the given children <p:sp> nodes.
    """
    grp = etree.Element(f"{{{P_NS}}}grpSp")

    nvGrpSpPr = etree.SubElement(grp, f"{{{P_NS}}}nvGrpSpPr")
    cNvPr = etree.SubElement(nvGrpSpPr, f"{{{P_NS}}}cNvPr")
    cNvPr.set("id", str(shape_id))
    cNvPr.set("name", name)
    etree.SubElement(nvGrpSpPr, f"{{{P_NS}}}cNvGrpSpPr")
    etree.SubElement(nvGrpSpPr, f"{{{P_NS}}}nvPr")

    grpSpPr = etree.SubElement(grp, f"{{{P_NS}}}grpSpPr")
    xfrm = etree.SubElement(grpSpPr, f"{{{A_NS}}}xfrm")
    off = etree.SubElement(xfrm, f"{{{A_NS}}}off")
    off.set("x", str(off_x)); off.set("y", str(off_y))
    ext = etree.SubElement(xfrm, f"{{{A_NS}}}ext")
    ext.set("cx", str(cx)); ext.set("cy", str(cy))
    chOff = etree.SubElement(xfrm, f"{{{A_NS}}}chOff")
    chOff.set("x", "0"); chOff.set("y", "0")
    chExt = etree.SubElement(xfrm, f"{{{A_NS}}}chExt")
    chExt.set("cx", str(cx)); chExt.set("cy", str(cy))

    for child in children:
        grp.append(child)

    return grp


def _make_sp_textbox(name: str, shape_id: int, x: int, y: int,
                     cx: int, cy: int, text: str) -> etree._Element:
    """Build a <p:sp> text box element with the given text."""
    sp = etree.Element(f"{{{P_NS}}}sp")
    nvSpPr = etree.SubElement(sp, f"{{{P_NS}}}nvSpPr")
    cNvPr = etree.SubElement(nvSpPr, f"{{{P_NS}}}cNvPr")
    cNvPr.set("id", str(shape_id)); cNvPr.set("name", name)
    cNvSpPr = etree.SubElement(nvSpPr, f"{{{P_NS}}}cNvSpPr")
    cNvSpPr.set("txBox", "1")
    etree.SubElement(nvSpPr, f"{{{P_NS}}}nvPr")

    spPr = etree.SubElement(sp, f"{{{P_NS}}}spPr")
    xfrm = etree.SubElement(spPr, f"{{{A_NS}}}xfrm")
    off = etree.SubElement(xfrm, f"{{{A_NS}}}off")
    off.set("x", str(x)); off.set("y", str(y))
    ext = etree.SubElement(xfrm, f"{{{A_NS}}}ext")
    ext.set("cx", str(cx)); ext.set("cy", str(cy))
    prstGeom = etree.SubElement(spPr, f"{{{A_NS}}}prstGeom")
    prstGeom.set("prst", "rect")
    etree.SubElement(prstGeom, f"{{{A_NS}}}avLst")

    txBody = etree.SubElement(sp, f"{{{P_NS}}}txBody")
    etree.SubElement(txBody, f"{{{A_NS}}}bodyPr")
    etree.SubElement(txBody, f"{{{A_NS}}}lstStyle")
    p = etree.SubElement(txBody, f"{{{A_NS}}}p")
    r = etree.SubElement(p, f"{{{A_NS}}}r")
    rPr = etree.SubElement(r, f"{{{A_NS}}}rPr")
    rPr.set("lang", "en-US"); rPr.set("sz", "1800")
    t = etree.SubElement(r, f"{{{A_NS}}}t")
    t.text = text
    return sp


def build_synthetic_template(dest: Path) -> Path:
    """
    Produce a minimal .pptx and return the path. Only the fields PptxEngine
    touches (shape names, text, table structure) are populated — enough to
    exercise the code paths we care about.
    """
    prs = Presentation()  # default 9x16 layout master
    blank = prs.slide_layouts[6]  # blank layout

    # ── Slide 0: a titled textbox ──
    slide0 = prs.slides.add_slide(blank)
    tb = slide0.shapes.add_textbox(Inches(1), Inches(0.5), Inches(8), Inches(1))
    tb.name = "Title"
    tf = tb.text_frame
    tf.text = "Sample Title — Replace Me"
    for run in tf.paragraphs[0].runs:
        run.font.size = Pt(24)

    # ── Slide 1: a group of three text boxes (the Issue-1 reproducer) ──
    slide1 = prs.slides.add_slide(blank)
    # Build children first
    child1 = _make_sp_textbox("Activity 1", 1001,
                              int(Inches(1)), int(Inches(1)),
                              int(Inches(4)), int(Inches(0.8)),
                              "Sample activity ONE — template placeholder A")
    child2 = _make_sp_textbox("Activity 2", 1002,
                              int(Inches(1)), int(Inches(2)),
                              int(Inches(4)), int(Inches(0.8)),
                              "Sample activity TWO — template placeholder B")
    child3 = _make_sp_textbox("Activity 3", 1003,
                              int(Inches(1)), int(Inches(3)),
                              int(Inches(4)), int(Inches(0.8)),
                              "Sample activity THREE — template placeholder C")
    grp = _make_group_xml(
        "Group 24", 1000,
        int(Inches(0.5)), int(Inches(0.5)),
        int(Inches(5)), int(Inches(3.5)),
        [child1, child2, child3],
    )
    slide1.shapes._spTree.append(grp)

    # Also add a plain title textbox so we can test mixed group + non-group
    title1 = slide1.shapes.add_textbox(Inches(6), Inches(0.5), Inches(3), Inches(1))
    title1.name = "SlideTitle"
    title1.text_frame.text = "Key Activities — Sample Heading"

    # ── Slide 2: a 3-column x 3-row table ──
    slide2 = prs.slides.add_slide(blank)
    tbl_shape = slide2.shapes.add_table(3, 3, Inches(0.5), Inches(1.5),
                                         Inches(9), Inches(3))
    tbl_shape.name = "MainTable"
    table = tbl_shape.table
    headers = ["Col A", "Col B", "Col C"]
    for ci, h in enumerate(headers):
        table.cell(0, ci).text = h
    for ri in (1, 2):
        for ci in range(3):
            table.cell(ri, ci).text = f"row{ri}-c{ci}"

    dest.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(dest))
    return dest


if __name__ == "__main__":
    import sys
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/synthetic_template.pptx")
    build_synthetic_template(out)
    print(f"wrote {out}")
