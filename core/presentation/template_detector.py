"""Template detector — extracts structural schema from PPTX files and renders slide images."""

import base64
import os
import shutil
import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.util import Emu


# -- Helper constants and functions ------------------------------------

_PH_NAMES = {
    PP_PLACEHOLDER.TITLE: "TITLE", PP_PLACEHOLDER.CENTER_TITLE: "CENTER_TITLE",
    PP_PLACEHOLDER.SUBTITLE: "SUBTITLE", PP_PLACEHOLDER.BODY: "BODY",
    PP_PLACEHOLDER.OBJECT: "OBJECT", PP_PLACEHOLDER.TABLE: "TABLE",
    PP_PLACEHOLDER.CHART: "CHART", PP_PLACEHOLDER.BITMAP: "PICTURE",
    PP_PLACEHOLDER.MEDIA_CLIP: "MEDIA", PP_PLACEHOLDER.ORG_CHART: "ORG_CHART",
    PP_PLACEHOLDER.DATE: "DATE", PP_PLACEHOLDER.FOOTER: "FOOTER",
    PP_PLACEHOLDER.SLIDE_NUMBER: "SLIDE_NUMBER",
}


def _shape_type_name(shape):
    try:
        return str(shape.shape_type).split("(")[0].strip()
    except Exception:
        return f"UNKNOWN({shape.shape_type})"


def _ph_type_name(ph_format):
    return _PH_NAMES.get(ph_format.type, str(ph_format.type))


# -- TemplateDetector --------------------------------------------------

class TemplateDetector:
    def detect(self, pptx_path: str) -> dict:
        prs = Presentation(pptx_path)
        return {
            "slide_width_emu": int(prs.slide_width),
            "slide_height_emu": int(prs.slide_height),
            "layout_catalog": [
                {"index": i, "name": l.name, "placeholder_count": len(l.placeholders)}
                for i, l in enumerate(prs.slide_layouts)
            ],
            "slides": [self._slide(idx, s) for idx, s in enumerate(prs.slides)],
        }

    def _slide(self, idx, slide):
        layout_name = slide.slide_layout.name
        layout_idx = None
        for i, l in enumerate(slide.slide_layout.slide_master.slide_layouts):
            if l.name == layout_name:
                layout_idx = i
                break
        return {
            "slide_index": idx, "layout_name": layout_name,
            "layout_index": layout_idx,
            "shapes": [self._shape(s) for s in slide.shapes],
        }

    def _shape(self, shape):
        d = {
            "name": shape.name, "shape_type": _shape_type_name(shape),
            "left": int(shape.left or 0), "top": int(shape.top or 0),
            "width": int(shape.width or 0), "height": int(shape.height or 0),
            "rotation": float(shape.rotation), "is_placeholder": shape.is_placeholder,
        }
        if shape.is_placeholder:
            ph = shape.placeholder_format
            d["placeholder_idx"] = ph.idx
            d["placeholder_type"] = _ph_type_name(ph)

        d["fill"] = self._fill(shape)
        d["line"] = self._line(shape)

        # Shadow (via XML — python-pptx doesn't expose it on all shapes)
        d["shadow"] = self._shadow(shape)

        if shape.has_text_frame:
            d["text_frame"] = self._text_frame(shape.text_frame, shape)
        if shape.has_table:
            d["table"] = self._table(shape.table)
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            d["image"] = {
                "content_type": shape.image.content_type,
                "blob_b64": base64.b64encode(shape.image.blob).decode(),
                "blob_size": len(shape.image.blob),
            }
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            d["children"] = [self._shape(c) for c in shape.shapes]
        return d

    def _fill(self, shape):
        r = {"type": None}
        try:
            if not hasattr(shape, "fill"):
                return r
            f = shape.fill
            if f.type is None:
                return r
            r["type"] = str(f.type).split("(")[0].strip()
            if f.fore_color:
                try:
                    r["color_rgb"] = str(f.fore_color.rgb)
                except Exception:
                    pass
                try:
                    if f.fore_color.theme_color:
                        r["color_theme"] = str(f.fore_color.theme_color)
                except Exception:
                    pass
        except Exception:
            pass
        return r

    def _line(self, shape):
        r = {"has_line": False}
        try:
            if not hasattr(shape, "line"):
                return r
            ln = shape.line
            if ln.fill and ln.fill.type is not None:
                r["has_line"] = True
                r["width"] = int(ln.width) if ln.width else None
                try:
                    r["color_rgb"] = str(ln.color.rgb)
                except Exception:
                    pass
        except Exception:
            pass
        return r

    def _shadow(self, shape):
        """Detect shadow via XML inspection."""
        shadow_data = {"has_shadow": False}
        try:
            sp_elem = shape._element
            # Look for effectLst > outerShdw
            ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
            effect_lst = sp_elem.find(f".//{{{ns}}}effectLst")
            if effect_lst is not None:
                outer_shdw = effect_lst.find(f"{{{ns}}}outerShdw")
                if outer_shdw is not None:
                    shadow_data["has_shadow"] = True
                    shadow_data["blur_rad"] = outer_shdw.get("blurRad")
                    shadow_data["dist"] = outer_shdw.get("dist")
                    shadow_data["dir"] = outer_shdw.get("dir")
        except Exception:
            pass
        return shadow_data

    def _text_frame(self, tf, shape=None):
        data = {"word_wrap": tf.word_wrap, "paragraphs": []}
        # Vertical anchor (top/middle/bottom)
        try:
            body_pr = shape._element.find(
                ".//{http://schemas.openxmlformats.org/drawingml/2006/main}bodyPr"
            ) if shape else None
            if body_pr is not None:
                data["vertical_anchor"] = body_pr.get("anchor")  # t, ctr, b
                data["auto_fit"] = body_pr.find(
                    "{http://schemas.openxmlformats.org/drawingml/2006/main}spAutoFit"
                ) is not None
        except Exception:
            pass
        for p in tf.paragraphs:
            pd = {
                "alignment": str(p.alignment) if p.alignment else None,
                "level": p.level, "runs": [],
            }
            if p.space_before is not None:
                pd["space_before"] = int(p.space_before)
            if p.space_after is not None:
                pd["space_after"] = int(p.space_after)
            if p.line_spacing is not None:
                pd["line_spacing"] = float(p.line_spacing)
            # Bullet type detection (XML level)
            pd["bullet"] = self._bullet_info(p)
            for run in p.runs:
                rd = {"text": run.text, "font": self._font(run.font)}
                # Text highlight (run-level)
                rd["highlight"] = self._run_highlight(run)
                pd["runs"].append(rd)
            data["paragraphs"].append(pd)
        return data

    def _bullet_info(self, para):
        """Detect bullet type: none, char, autoNum, or inherited."""
        ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
        pPr = para._p.find(f"{{{ns}}}pPr")
        if pPr is None:
            return {"type": "inherit"}
        buNone = pPr.find(f"{{{ns}}}buNone")
        if buNone is not None:
            return {"type": "none"}
        buAutoNum = pPr.find(f"{{{ns}}}buAutoNum")
        if buAutoNum is not None:
            return {"type": "autoNum", "autoNum_type": buAutoNum.get("type")}
        buChar = pPr.find(f"{{{ns}}}buChar")
        if buChar is not None:
            return {"type": "char", "char": buChar.get("char")}
        return {"type": "inherit"}

    def _run_highlight(self, run):
        """Detect text highlight color on a run."""
        ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
        rPr = run._r.find(f"{{{ns}}}rPr")
        if rPr is not None:
            hl = rPr.find(f"{{{ns}}}highlight")
            if hl is not None:
                srgb = hl.find(f"{{{ns}}}srgbClr")
                if srgb is not None:
                    return {"color_rgb": srgb.get("val")}
        return None

    def _font(self, f):
        d = {
            "name": f.name,
            "size_pt": round(f.size / 12700, 1) if f.size else None,
            "size_emu": int(f.size) if f.size else None,
            "bold": f.bold, "italic": f.italic, "underline": f.underline,
        }
        try:
            if f.color and f.color.rgb:
                d["color_rgb"] = str(f.color.rgb)
            elif f.color and f.color.theme_color:
                d["color_theme"] = str(f.color.theme_color)
        except (AttributeError, TypeError):
            pass
        return d

    def _table(self, tbl):
        td = {
            "rows": len(tbl.rows), "cols": len(tbl.columns),
            "col_widths": [int(c.width) for c in tbl.columns],
            "row_heights": [int(r.height) for r in tbl.rows],
            "cells": [],
        }
        for ri, row in enumerate(tbl.rows):
            rc = []
            for ci, cell in enumerate(row.cells):
                cd = {"row": ri, "col": ci, "text": cell.text}
                try:
                    fill = cell.fill
                    if fill.type is not None:
                        cd["fill_color"] = str(fill.fore_color.rgb) if fill.fore_color and fill.fore_color.rgb else None
                except Exception:
                    pass
                if cell.text_frame and cell.text_frame.paragraphs:
                    cd["paragraphs"] = []
                    for para in cell.text_frame.paragraphs:
                        pdata = {"alignment": str(para.alignment) if para.alignment else None, "runs": []}
                        for run in para.runs:
                            pdata["runs"].append({"text": run.text, "font": self._font(run.font)})
                        cd["paragraphs"].append(pdata)
                rc.append(cd)
            td["cells"].append(rc)
        return td


# -- PPTX to slide images (via LibreOffice + pdf2image) ----------------

def pptx_to_pdf(pptx_path: str, pdf_path: str, soffice_path: str = None):
    """Convert PPTX to PDF using LibreOffice headless mode.

    Args:
        pptx_path: path to the PPTX file
        pdf_path: desired output PDF path
        soffice_path: optional explicit path to the soffice binary.
            If not provided, searches standard locations.
    """
    pptx_abs = str(Path(pptx_path).resolve())
    pdf_dir = str(Path(pdf_path).resolve().parent)

    # Find LibreOffice
    soffice = soffice_path
    if not soffice:
        for candidate in [
            "/Applications/LibreOffice.app/Contents/MacOS/soffice",
            shutil.which("soffice"),
            shutil.which("libreoffice"),
        ]:
            if candidate and os.path.exists(candidate):
                soffice = candidate
                break

    if not soffice:
        raise RuntimeError("LibreOffice not found. Install with: brew install --cask libreoffice")

    subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", pdf_dir, pptx_abs],
        check=True, capture_output=True, timeout=120,
    )

    # LibreOffice names output as <original_stem>.pdf
    generated = os.path.join(pdf_dir, Path(pptx_abs).stem + ".pdf")
    if generated != pdf_path:
        shutil.move(generated, pdf_path)

    if not os.path.exists(pdf_path):
        raise RuntimeError(f"PDF not created at {pdf_path}")


def pptx_to_slide_images(pptx_path: str, output_dir: str, dpi: int = 150,
                         soffice_path: str = None) -> list:
    """Convert PPTX to per-slide PNG images via PDF intermediate.

    Args:
        pptx_path: path to the PPTX file
        output_dir: directory to save slide PNG images
        dpi: resolution for rendered images (default 150)
        soffice_path: optional explicit path to the soffice binary

    Returns:
        List of paths to the generated PNG images.
    """
    from pdf2image import convert_from_path

    os.makedirs(output_dir, exist_ok=True)
    pdf_path = os.path.join(output_dir, "temp.pdf")

    pptx_to_pdf(pptx_path, pdf_path, soffice_path=soffice_path)

    images = convert_from_path(pdf_path, dpi=dpi)

    paths = []
    for i, img in enumerate(images):
        p = os.path.join(output_dir, f"slide_{i+1:02d}.png")
        img.save(p)
        paths.append(p)

    os.remove(pdf_path)
    return paths
