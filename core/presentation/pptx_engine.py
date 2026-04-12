"""PPTX clone-and-modify engine — generates new presentations by editing a clone."""

import shutil
import copy as copymod
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu

NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
SLIDE_RELTYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"


class PptxEngine:
    """
    Clones an original PPTX and applies modifications by shape name.
    Preserves all theme, branding, colors, fonts — only changes content.
    """

    def assemble_deck(self, source_pptx: str, selected_slide_indices: list[int],
                      slide_contents: list[dict], output_path: str) -> str:
        """
        Build a new PPTX from selected slides with new content.

        Approach: Start from a copy of the source (for theme/master). Remove ALL
        slides. For each entry in the lineup, read a FRESH copy of that slide from
        the source file, add it, then apply modifications. This guarantees every
        slide starts clean from the original template — no contamination.

        Args:
            source_pptx: path to original template PPTX
            selected_slide_indices: which slides to use, in desired order (can have duplicates)
            slide_contents: list of modification dicts, one per selected slide.
                Each dict has: {"modifications": [{"action": ..., "shape_name": ..., ...}]}
            output_path: where to save the output PPTX
        """
        import copy as copymod

        # Read source once — we'll pull fresh shape XML from here for each slide
        source_prs = Presentation(source_pptx)
        source_total = len(source_prs.slides)

        # Cache: for each source slide index, store a clean copy of its shape elements
        # This is read ONCE from the original, so every usage gets a fresh copy
        source_shapes_cache = {}
        for idx in set(selected_slide_indices):
            if idx >= source_total:
                continue
            src_slide = source_prs.slides[idx]
            shape_elems = []
            for elem in src_slide.shapes._spTree:
                tag = elem.tag
                local = tag.split('}')[-1] if '}' in tag else tag
                if local in ('sp', 'pic', 'graphicFrame', 'grpSp', 'cxnSp'):
                    shape_elems.append(elem)
            source_shapes_cache[idx] = {
                "layout_name": src_slide.slide_layout.name,
                "shape_elems": shape_elems,
            }

        # Start output from a copy (preserves theme/master/layouts)
        shutil.copy2(source_pptx, output_path)
        prs = Presentation(output_path)

        # Remove ALL existing slides
        sld_id_lst = prs.slides._sldIdLst
        for sld_id in list(sld_id_lst):
            rId = sld_id.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            )
            sld_id_lst.remove(sld_id)
            if rId:
                try:
                    prs.part.rels.pop(rId)
                except Exception:
                    pass

        # For each lineup entry: add a blank slide, paste FRESH shape copies, apply mods
        for sel_idx, content in zip(selected_slide_indices, slide_contents):
            if sel_idx not in source_shapes_cache:
                continue

            cached = source_shapes_cache[sel_idx]

            # Find matching layout
            target_layout = None
            for l in prs.slide_layouts:
                if l.name == cached["layout_name"]:
                    target_layout = l
                    break
            if target_layout is None:
                target_layout = prs.slide_layouts[0]

            new_slide = prs.slides.add_slide(target_layout)

            # Record which shapes came from the layout (branding — keep these!)
            layout_shape_names = {s.name for s in new_slide.shapes}

            # Remove only PLACEHOLDER shapes auto-added by the layout
            # (these are empty placeholders that duplicate our source shapes)
            # Keep non-placeholder layout shapes (logos, decorative lines, footers)
            for shape_elem in list(new_slide.shapes._spTree):
                tag = shape_elem.tag
                local = tag.split('}')[-1] if '}' in tag else tag
                if local == 'sp':
                    # Check if it's a placeholder (has <p:ph> element)
                    ph = shape_elem.find('.//{http://schemas.openxmlformats.org/presentationml/2006/main}ph')
                    if ph is not None:
                        new_slide.shapes._spTree.remove(shape_elem)

            # Paste FRESH deep copies of the original shapes
            copied_shape_names = set()
            for elem in cached["shape_elems"]:
                new_elem = copymod.deepcopy(elem)
                new_slide.shapes._spTree.append(new_elem)
                # Extract shape name from XML
                nvSpPr = new_elem.find('.//{http://schemas.openxmlformats.org/presentationml/2006/main}nvSpPr')
                if nvSpPr is None:
                    nvSpPr = new_elem.find('.//{http://schemas.openxmlformats.org/presentationml/2006/main}nvGrpSpPr')
                if nvSpPr is None:
                    nvSpPr = new_elem.find('.//{http://schemas.openxmlformats.org/presentationml/2006/main}nvGraphicFramePr')
                if nvSpPr is None:
                    nvSpPr = new_elem.find('.//{http://schemas.openxmlformats.org/presentationml/2006/main}nvPicPr')
                if nvSpPr is not None:
                    cNvPr = nvSpPr.find('{http://schemas.openxmlformats.org/presentationml/2006/main}cNvPr')
                    if cNvPr is not None:
                        copied_shape_names.add(cNvPr.get('name', ''))

            # Determine which shapes the LLM explicitly targets
            targeted_shapes = {m.get("shape_name") for m in content.get("modifications", [])}
            for m in content.get("modifications", []):
                if m.get("shape_path"):
                    targeted_shapes.add(m["shape_path"].split(">")[0].strip())

            # Check if any chart-draw action exists (draw_timeline, draw_process_flow)
            has_chart_draw = any(
                m.get("action", "").startswith("draw_") for m in content.get("modifications", [])
            )

            # Clear ALL text and table content from source shapes AND layout placeholders.
            # Only keep: non-placeholder layout shapes (logos, decorative elements, images).
            for shape in new_slide.shapes:
                if shape.name in targeted_shapes:
                    continue  # LLM will handle this shape

                is_layout = shape.name in layout_shape_names
                if is_layout:
                    # Layout shapes: only clear placeholders (have template sample text)
                    is_placeholder = hasattr(shape, 'placeholder_format') and shape.placeholder_format is not None
                    if not is_placeholder:
                        continue  # keep logos, decorative rectangles, images

                # Clear text frames
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        para.clear()

                # Clear tables
                if shape.has_table:
                    if has_chart_draw:
                        # If a chart is being drawn, remove the old table entirely
                        # to prevent overlap
                        sp = shape._element
                        sp.getparent().remove(sp)
                    else:
                        # Just clear cell text
                        for row in shape.table.rows:
                            for cell in row.cells:
                                if cell.text_frame:
                                    for para in cell.text_frame.paragraphs:
                                        para.clear()

            # Apply modifications
            for mod in content.get("modifications", []):
                self._apply_modification(new_slide, mod)

        prs.save(output_path)
        return output_path

    def _apply_modification(self, slide, mod: dict):
        action = mod.get("action", "")
        if action == "keep_as_is":
            return

        # replace_nested_text doesn't need a top-level shape lookup
        if action == "replace_nested_text":
            self._replace_nested_text(slide, mod.get("shape_path", ""), mod.get("new_text", ""))
            return

        # Chart actions — draw directly on the slide
        # These remove all existing non-layout content shapes first to prevent overlap
        if action in ("draw_timeline", "draw_process_flow"):
            from .chart_builder import build_timeline_on_slide, build_process_flow_on_slide
            # Remove existing source shapes (text boxes, tables, groups) to clear the canvas
            # Keep layout-inherited shapes (logos, backgrounds)
            for shape_elem in list(slide.shapes._spTree):
                tag = shape_elem.tag
                local = tag.split('}')[-1] if '}' in tag else tag
                if local in ('sp', 'graphicFrame', 'grpSp'):
                    slide.shapes._spTree.remove(shape_elem)

            if action == "draw_timeline":
                build_timeline_on_slide(
                    slide, mod.get("title", "Timeline"),
                    mod.get("items", []), mod.get("columns", []),
                )
            else:
                build_process_flow_on_slide(
                    slide, mod.get("title", "Process Flow"),
                    mod.get("steps", []),
                )
            return

        shape_name = mod.get("shape_name", "")
        target = self._find_shape(slide, shape_name)

        if target is None:
            return

        if action == "replace_text":
            self._replace_text(target, mod.get("new_text", ""))
        elif action == "set_bullet_list":
            self._set_list(target, mod.get("items", []), numbered=False)
        elif action == "set_numbered_list":
            self._set_list(target, mod.get("items", []), numbered=True)
        elif action == "set_table_data":
            self._set_table(target, mod.get("rows", []))
        elif action == "set_group_items":
            self._set_group_items(target, mod.get("items", []))
        elif action == "remove_shape":
            sp = target._element
            sp.getparent().remove(sp)

    def _find_shape(self, slide, name: str):
        for shape in slide.shapes:
            if shape.name == name:
                return shape
        return None

    # -- Group manipulation -------------------------------------------

    def _set_group_items(self, group_shape, items: list):
        """Modify repeated items inside a GROUP shape.

        Finds sub-groups or text boxes inside the group, matches them by position
        (top-to-bottom), and replaces text in each. Can remove excess items.

        items: list of strings — one per group item
        """
        if group_shape.shape_type != MSO_SHAPE_TYPE.GROUP:
            return

        # Collect text-containing children, sorted by vertical position
        text_children = []
        for child in group_shape.shapes:
            if child.has_text_frame and child.text_frame.text.strip():
                text_children.append(child)
            elif child.shape_type == MSO_SHAPE_TYPE.GROUP:
                # Nested group — find text inside it
                for grandchild in child.shapes:
                    if grandchild.has_text_frame and grandchild.text_frame.text.strip():
                        text_children.append(grandchild)
                        break  # one text per sub-group

        text_children.sort(key=lambda s: s.top or 0)

        # Replace text in existing items
        for i, text in enumerate(items):
            if i < len(text_children):
                child = text_children[i]
                style = self._capture_run_style(child.text_frame)
                child.text_frame.paragraphs[0].clear()
                self._add_formatted_runs(child.text_frame.paragraphs[0], text, style)

        # Remove excess items (from bottom up) — remove the whole sub-group
        if len(items) < len(text_children):
            for child in text_children[len(items):]:
                parent = child._element.getparent()
                # If the text is inside a nested group, remove the whole group
                grp_tag = parent.tag
                if grp_tag.endswith('}grpSp'):
                    parent.getparent().remove(parent)
                else:
                    parent.remove(child._element)

    def _replace_nested_text(self, slide, shape_path: str, new_text: str):
        """Replace text in a nested shape using a 'Parent > Child > TextBox' path.

        shape_path: "Group 24 > Group 1 > TextBox 23"
        """
        parts = [p.strip() for p in shape_path.split(">")]

        # Start from the slide
        current_shapes = slide.shapes
        target = None

        for part_name in parts:
            found = None
            for shape in current_shapes:
                if shape.name == part_name:
                    found = shape
                    break
            if found is None:
                return  # path not found

            if found.shape_type == MSO_SHAPE_TYPE.GROUP:
                current_shapes = found.shapes
                target = found
            else:
                target = found
                break

        if target and target.has_text_frame:
            style = self._capture_run_style(target.text_frame)
            while len(target.text_frame.paragraphs) > 1:
                target.text_frame.paragraphs[-1]._p.getparent().remove(
                    target.text_frame.paragraphs[-1]._p)
            target.text_frame.paragraphs[0].clear()
            self._add_formatted_runs(target.text_frame.paragraphs[0], new_text, style)

    def _remove_slide(self, prs, idx: int):
        if idx >= len(prs.slides):
            return
        sld_id = prs.slides._sldIdLst[idx]
        rId = sld_id.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )
        prs.slides._sldIdLst.remove(sld_id)
        if rId:
            try:
                prs.part.rels.pop(rId)
            except Exception:
                pass

    # -- Formatted text parsing ----------------------------------------

    @staticmethod
    def _parse_formatted_text(text: str) -> list[dict]:
        """Parse text with **bold** markers into a list of {text, bold} segments.

        Example: "This is **important** info" ->
            [{"text": "This is ", "bold": False},
             {"text": "important", "bold": True},
             {"text": " info", "bold": False}]
        """
        import re
        segments = []
        parts = re.split(r'(\*\*.*?\*\*)', text)
        for part in parts:
            if not part:
                continue
            if part.startswith('**') and part.endswith('**'):
                segments.append({"text": part[2:-2], "bold": True})
            else:
                segments.append({"text": part, "bold": False})
        return segments if segments else [{"text": text, "bold": False}]

    def _add_formatted_runs(self, para, text: str, base_style: dict):
        """Add runs to a paragraph, handling **bold** markers."""
        segments = self._parse_formatted_text(text)
        for seg in segments:
            run = para.add_run()
            run.text = seg["text"]
            # Apply base style but override bold based on markers
            style_copy = dict(base_style)
            style_copy["bold"] = seg["bold"]
            self._apply_run_style(run, style_copy)

    # -- Text replacement ---------------------------------------------

    def _replace_text(self, shape, new_text: str):
        if not shape.has_text_frame:
            return
        tf = shape.text_frame
        style = self._capture_run_style(tf)

        while len(tf.paragraphs) > 1:
            tf.paragraphs[-1]._p.getparent().remove(tf.paragraphs[-1]._p)

        para = tf.paragraphs[0]
        para.clear()
        self._add_formatted_runs(para, new_text, style)

    # -- List (bullet / numbered) -------------------------------------

    def _set_list(self, shape, items: list, numbered: bool = False):
        if not shape.has_text_frame:
            return
        tf = shape.text_frame
        style = self._capture_run_style(tf)
        para_style = self._capture_para_style(tf)

        while len(tf.paragraphs) > 1:
            tf.paragraphs[-1]._p.getparent().remove(tf.paragraphs[-1]._p)

        for i, text in enumerate(items):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if i == 0:
                para.clear()
            self._add_formatted_runs(para, text, style)
            self._apply_para_style(para, para_style)

            pPr = para._p.find(f"{{{NS}}}pPr")
            if pPr is None:
                pPr = etree.SubElement(para._p, f"{{{NS}}}pPr")
                para._p.insert(0, pPr)
            for tag in ["buNone", "buChar", "buAutoNum"]:
                el = pPr.find(f"{{{NS}}}{tag}")
                if el is not None:
                    pPr.remove(el)
            if numbered:
                etree.SubElement(pPr, f"{{{NS}}}buAutoNum").set("type", "arabicPeriod")
            else:
                etree.SubElement(pPr, f"{{{NS}}}buChar").set("char", "\u2022")

    # -- Table ---------------------------------------------------------

    # Default cell padding (in EMU)
    _CELL_PADDING = Emu(45720)  # ~0.05 inches

    def _set_table(self, shape, rows: list):
        if not shape.has_table:
            return
        table = shape.table
        existing_cols = len(table.columns)

        # Add/remove rows
        while len(table.rows) < len(rows):
            tbl_elem = table._tbl
            last_tr = tbl_elem.findall(f"{{{NS}}}tr")[-1]
            tbl_elem.append(copymod.deepcopy(last_tr))

        while len(table.rows) > len(rows) and len(table.rows) > 1:
            tbl_elem = table._tbl
            tbl_elem.remove(tbl_elem.findall(f"{{{NS}}}tr")[-1])

        # Determine how many columns the new data uses
        data_cols = max((len(row) for row in rows), default=0) if rows else 0

        # Fill cells
        for ri, row_data in enumerate(rows):
            if ri >= len(table.rows):
                break
            for ci in range(existing_cols):
                cell = table.cell(ri, ci)

                # Set cell padding
                cell.margin_left = self._CELL_PADDING
                cell.margin_right = self._CELL_PADDING
                cell.margin_top = self._CELL_PADDING
                cell.margin_bottom = self._CELL_PADDING

                if ci < len(row_data):
                    text = str(row_data[ci])
                else:
                    text = ""  # Clear unused columns

                if cell.text_frame:
                    for p in cell.text_frame.paragraphs:
                        p.clear()
                    if text:
                        self._add_formatted_runs(
                            cell.text_frame.paragraphs[0], text,
                            self._capture_run_style(cell.text_frame) if cell.text_frame.paragraphs[0].runs else {}
                        )
                    # Remove any bullet formatting from table cells
                    for p in cell.text_frame.paragraphs:
                        pPr = p._p.find(f"{{{NS}}}pPr")
                        if pPr is not None:
                            for tag in ["buChar", "buAutoNum"]:
                                el = pPr.find(f"{{{NS}}}{tag}")
                                if el is not None:
                                    pPr.remove(el)

    # -- Style helpers -------------------------------------------------

    def _capture_run_style(self, tf) -> dict:
        for para in tf.paragraphs:
            for run in para.runs:
                if run.text.strip():
                    return self._font_to_dict(run.font)
        if tf.paragraphs and tf.paragraphs[0].runs:
            return self._font_to_dict(tf.paragraphs[0].runs[0].font)
        return {}

    def _font_to_dict(self, font) -> dict:
        d = {}
        if font.name:
            d["name"] = font.name
        if font.size:
            d["size"] = int(font.size)
        if font.bold is not None:
            d["bold"] = font.bold
        if font.italic is not None:
            d["italic"] = font.italic
        try:
            if font.color and font.color.rgb:
                d["color_rgb"] = str(font.color.rgb)
        except Exception:
            pass
        return d

    def _apply_run_style(self, run, style: dict):
        if not style:
            return
        f = run.font
        if "name" in style:
            f.name = style["name"]
        if "size" in style:
            f.size = style["size"]
        if "bold" in style:
            f.bold = style["bold"]
        if "italic" in style:
            f.italic = style["italic"]
        if "color_rgb" in style:
            f.color.rgb = RGBColor.from_string(style["color_rgb"])

    def _capture_para_style(self, tf) -> dict:
        for para in tf.paragraphs:
            if para.text.strip():
                d = {"level": para.level}
                if para.alignment:
                    d["alignment"] = para.alignment
                if para.space_before is not None:
                    d["space_before"] = int(para.space_before)
                if para.space_after is not None:
                    d["space_after"] = int(para.space_after)
                return d
        return {}

    def _apply_para_style(self, para, style: dict):
        if not style:
            return
        if "alignment" in style:
            para.alignment = style["alignment"]
        if "level" in style:
            para.level = style["level"]
        if "space_before" in style:
            para.space_before = Emu(style["space_before"])
        if "space_after" in style:
            para.space_after = Emu(style["space_after"])
