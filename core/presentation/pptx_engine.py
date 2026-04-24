"""PPTX clone-and-modify engine — generates new presentations by editing a clone."""

import logging
import shutil
import copy as copymod
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu

logger = logging.getLogger(__name__)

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

            # Collect every path the LLM explicitly targets so we don't clear what
            # the modification step will fill in. We track three disjoint things:
            #   * targeted_paths — full "Parent > Child" paths (for replace_nested_text)
            #   * targeted_names — bare leaf names reached via replace_nested_text paths
            #   * opaque_targets — shape_names targeted by actions that manage a
            #     shape's children themselves (e.g. set_group_items reads the
            #     existing text of the group's children to decide where to write,
            #     so we must NOT pre-clear them)
            targeted_paths: set[str] = set()
            targeted_names: set[str] = set()
            opaque_targets: set[str] = set()
            for m in content.get("modifications", []):
                name = m.get("shape_name")
                if name:
                    # Any modification that targets a shape by plain name owns
                    # that shape's contents — don't touch it from the clearer.
                    opaque_targets.add(name)
                    targeted_paths.add(name)  # top-level name doubles as path
                path = m.get("shape_path")
                if path:
                    norm = " > ".join(p.strip() for p in path.split(">"))
                    targeted_paths.add(norm)
                    # The leaf name is also a valid shortcut target
                    parts = [p.strip() for p in path.split(">")]
                    if parts:
                        targeted_names.add(parts[-1])

            # Check if any chart-draw action exists (draw_timeline, draw_process_flow)
            has_chart_draw = any(
                m.get("action", "").startswith("draw_") for m in content.get("modifications", [])
            )


            # Walk shapes recursively so GroupShape children get cleared too. Any
            # shape whose full path matches a target is left alone (the LLM will
            # fill it). Non-placeholder layout shapes are preserved at the top
            # level so branding / logos survive.
            self._clear_untargeted_shapes(
                new_slide.shapes, layout_shape_names,
                targeted_paths, targeted_names, opaque_targets, has_chart_draw,
            )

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
            logger.warning(
                "PptxEngine: shape %r not found on slide for action %r — modification skipped",
                shape_name, action,
            )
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
        """Locate a shape by name, recursing into GroupShape children.

        Accepts either a bare shape name (e.g. "TextBox 23") or a path string
        ("Group 24 > Group 1 > TextBox 23"). The LLM sometimes uses the path
        form in the `shape_name` field for nested targets — treat both as
        first-class lookups.
        """
        if name and ">" in name:
            return self._find_shape_by_path(slide.shapes, name)
        return self._find_shape_in(slide.shapes, name)

    def _find_shape_in(self, shapes, name: str):
        for shape in shapes:
            if shape.name == name:
                return shape
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                found = self._find_shape_in(shape.shapes, name)
                if found is not None:
                    return found
        return None

    def _find_shape_by_path(self, shapes, path: str):
        """Walk "A > B > C" through nested GroupShapes and return the leaf."""
        parts = [p.strip() for p in path.split(">") if p.strip()]
        if not parts:
            return None
        current = shapes
        found = None
        for i, part in enumerate(parts):
            match = None
            for shape in current:
                if shape.name == part:
                    match = shape
                    break
            if match is None:
                return None
            found = match
            # Descend into the next level if we still have path segments to go
            if i < len(parts) - 1:
                if match.shape_type != MSO_SHAPE_TYPE.GROUP:
                    return None
                current = match.shapes
        return found

    # -- Shape clearing ------------------------------------------------

    def _clear_untargeted_shapes(self, shapes, layout_shape_names,
                                 targeted_paths, targeted_names, opaque_targets,
                                 has_chart_draw, parent_path: str = ""):
        """
        Recurse through `shapes`, clearing text / tables on anything the LLM
        hasn't promised to fill. At the top level we preserve layout shapes
        (logos, footer strips) that have no placeholder.

        Opaque targets (shapes the LLM targets by bare shape_name) are skipped
        entirely — the corresponding action (e.g. set_group_items) needs the
        original children intact to decide where to write. For groups reached
        only via a shape_path (no bare shape_name target), we DO recurse so
        untargeted siblings get cleaned up.
        """
        top_level = not parent_path
        for shape in shapes:
            name = shape.name or ""
            path = f"{parent_path} > {name}" if parent_path else name

            # Top-level: keep branding shapes (logos, decorative frames, footers)
            if top_level and name in layout_shape_names:
                is_placeholder = hasattr(shape, "placeholder_format") and shape.placeholder_format is not None
                if not is_placeholder:
                    continue

            is_group = shape.shape_type == MSO_SHAPE_TYPE.GROUP
            is_opaque_target = name in opaque_targets
            is_path_targeted = path in targeted_paths or name in targeted_names

            if is_opaque_target:
                # LLM owns this shape — skip the clearer entirely. The action
                # handler (set_group_items / replace_text / etc.) will manage
                # its contents.
                continue

            if is_group:
                # Groups themselves hold no text; recurse so untargeted children
                # inside this group get cleared. (The group's name wasn't an
                # opaque target — handled above.)
                self._clear_untargeted_shapes(
                    shape.shapes, layout_shape_names,
                    targeted_paths, targeted_names, opaque_targets,
                    has_chart_draw, path,
                )
                continue

            if is_path_targeted:
                continue  # LLM modification step will overwrite this leaf

            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    para.clear()

            if shape.has_table:
                if has_chart_draw:
                    sp = shape._element
                    sp.getparent().remove(sp)
                else:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            if cell.text_frame:
                                for para in cell.text_frame.paragraphs:
                                    para.clear()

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

        # Strip markdown bullet prefixes before placing — the template owns
        # the bullet glyph.
        items = [self._strip_markdown_bullet(str(t)) for t in items]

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
            new_text = self._sanitize_text(new_text)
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

    # -- Markdown-bullet sanitization ----------------------------------

    # Leading markers we strip before placing text in a bulleted/templated
    # text frame. The template owns the bullet glyph via <a:buChar> / <a:buAutoNum>;
    # if the LLM includes a literal "- " / "• " prefix the rendered slide gets
    # a double bullet (template glyph + the dash).
    _BULLET_PREFIXES = ("- ", "• ", "* ", "– ", "— ", "· ", "● ", "○ ")

    @classmethod
    def _strip_markdown_bullet(cls, line: str, strip_numeric: bool = False) -> str:
        """Strip one leading bullet/ordinal marker from a single line.

        Keeps leading whitespace so indented nested bullets stay indented.
        `strip_numeric=True` also removes `1. ` / `2) ` style prefixes (used
        when we know the destination is a numbered list).
        """
        stripped = line.lstrip()
        indent = line[: len(line) - len(stripped)]
        for prefix in cls._BULLET_PREFIXES:
            if stripped.startswith(prefix):
                return indent + stripped[len(prefix):].lstrip()
        if strip_numeric:
            import re
            m = re.match(r"^(\d+[.)])\s+", stripped)
            if m:
                return indent + stripped[m.end():]
        return line

    @classmethod
    def _sanitize_text(cls, text: str, strip_numeric: bool = False) -> str:
        """Strip markdown bullet markers from every line of `text`."""
        if not text:
            return text
        return "\n".join(
            cls._strip_markdown_bullet(line, strip_numeric=strip_numeric)
            for line in text.split("\n")
        )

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

        # Drop markdown bullet prefixes — the template owns the bullet glyph.
        new_text = self._sanitize_text(new_text)

        while len(tf.paragraphs) > 1:
            tf.paragraphs[-1]._p.getparent().remove(tf.paragraphs[-1]._p)

        # Support multi-line replacement text (one paragraph per line)
        lines = new_text.split("\n") if new_text else [""]
        for i, line in enumerate(lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if i == 0:
                para.clear()
            self._add_formatted_runs(para, line, style)

    # -- List (bullet / numbered) -------------------------------------

    def _set_list(self, shape, items: list, numbered: bool = False):
        if not shape.has_text_frame:
            return
        tf = shape.text_frame
        style = self._capture_run_style(tf)
        para_style = self._capture_para_style(tf)

        # Strip the LLM's leading dash / bullet / numeric markers. The template
        # supplies its own glyph (buChar / buAutoNum) — otherwise the slide
        # renders "- Foo" with the template's bullet *plus* the dash.
        items = [
            self._strip_markdown_bullet(str(it), strip_numeric=numbered)
            for it in items
        ]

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

        # Expand columns in-place if the data is wider than the template. Adds
        # one <a:gridCol> per extra column, clones the last <a:tc> into every
        # row, and re-balances widths so the total table width stays unchanged.
        # If expansion is refused (merged cells, malformed table), we fall back
        # to the template's column count — extra data columns are dropped, but
        # the build succeeds without crashing.
        if data_cols > existing_cols:
            self._expand_table_columns(table, data_cols)
        total_cols = len(table.columns)

        # Strip <a:tableStyleId> from the table's <a:tblPr>. PowerPoint applies
        # the preset identified by this ID (per-row / per-column color rules)
        # ON TOP of the direct cell fills + run properties we preserve. That
        # preset is interpreted inconsistently vs LibreOffice / Mac Preview /
        # the web preview, producing cases where header text disappears or
        # the cloned column paints with the wrong emphasis. The direct cell
        # styling we preserve in every cell (fill + run rPr) is sufficient on
        # its own — removing tableStyleId makes PowerPoint render to match
        # the preview.
        self._strip_table_style_id(table)

        # If the template's header row has merged cells (gridSpan / hMerge)
        # AND the LLM provided more distinct header values than the row has
        # visible cells, un-merge row 0 so every header lands. Body rows are
        # left alone — their merges are typically intentional (e.g. a
        # "Phase" column that vertically merges across sub-rows).
        if rows:
            self._maybe_unmerge_header_row(table, len(rows[0]))

        # Fill cells
        for ri, row_data in enumerate(rows):
            if ri >= len(table.rows):
                break
            for ci in range(total_cols):
                cell = table.cell(ri, ci)
                if self._is_merged_secondary(cell):
                    # hMerge/vMerge secondary cells are the "hidden" half of a
                    # merge. Writing to them drops the text into an invisible
                    # cell. Skip the write; if the caller supplied a value here
                    # the merge-origin cell already received the semantically-
                    # correct value from an adjacent column.
                    continue

                # Set cell padding
                cell.margin_left = self._CELL_PADDING
                cell.margin_right = self._CELL_PADDING
                cell.margin_top = self._CELL_PADDING
                cell.margin_bottom = self._CELL_PADDING

                if ci < len(row_data):
                    text = self._sanitize_text(str(row_data[ci]))
                else:
                    text = ""  # Clear unused columns

                if cell.text_frame:
                    # Replace the cell's text while preserving the TEMPLATE's
                    # original <a:rPr> XML — theme colors (<a:schemeClr>),
                    # theme font refs, size, bold, italics all survive intact.
                    # This is necessary because python-pptx's font API can't
                    # round-trip schemeClr / theme font references, and those
                    # are what the template uses for e.g. white text on a
                    # dark-navy footer row.
                    self._swap_cell_text_preserving_rpr(cell, text)
                    # Remove any bullet formatting from table cells
                    for p in cell.text_frame.paragraphs:
                        pPr = p._p.find(f"{{{NS}}}pPr")
                        if pPr is not None:
                            for tag in ["buChar", "buAutoNum"]:
                                el = pPr.find(f"{{{NS}}}{tag}")
                                if el is not None:
                                    pPr.remove(el)

    @staticmethod
    def _strip_table_style_id(table) -> None:
        """Remove <a:tableStyleId> from tblPr, and clear tblPr@firstRow /
        bandRow / firstCol / lastCol / bandCol / lastRow flags.

        Without this, PowerPoint applies the built-in table-style preset on
        top of our direct fills + run formatting, and its preset rules route
        differently from LibreOffice (which quietly ignores the preset). With
        the preset gone, PowerPoint renders using only the cell-level formatting
        we preserved from the template — matching every other renderer.
        """
        tbl_elem = table._tbl
        tblPr = tbl_elem.find(f"{{{NS}}}tblPr")
        if tblPr is None:
            return
        for el in list(tblPr.findall(f"{{{NS}}}tableStyleId")):
            tblPr.remove(el)
        for attr in ("firstRow", "lastRow", "firstCol", "lastCol",
                     "bandRow", "bandCol"):
            if attr in tblPr.attrib:
                del tblPr.attrib[attr]

    @staticmethod
    def _maybe_unmerge_header_row(table, header_values_len: int) -> None:
        """Strip gridSpan / rowSpan / hMerge / vMerge from row 0 if the LLM
        supplied more distinct header values than the row has VISIBLE cells
        (i.e. non-secondary cells). This keeps the template's body-row
        merges intact while letting new header data land in every column.
        """
        tbl_elem = table._tbl
        rows = tbl_elem.findall(f"{{{NS}}}tr")
        if not rows:
            return
        row0 = rows[0]
        tcs = row0.findall(f"{{{NS}}}tc")
        # Visible (non-secondary) cells = those WITHOUT hMerge="1" / vMerge="1"
        visible = [tc for tc in tcs if not tc.get("hMerge") and not tc.get("vMerge")]
        if len(visible) >= header_values_len:
            return  # the merge leaves enough visible slots for the headers
        # Strip merge attrs from every row-0 cell
        for tc in tcs:
            for attr in ("gridSpan", "rowSpan", "hMerge", "vMerge"):
                if attr in tc.attrib:
                    del tc.attrib[attr]
        logger.info(
            "PptxEngine: un-merged header row (had %d visible cells, "
            "LLM provided %d headers)", len(visible), header_values_len,
        )

    @staticmethod
    def _is_merged_secondary(cell) -> bool:
        """Return True if the cell is the hidden half of a horizontal or
        vertical merge (hMerge="1" or vMerge="1"). Writing to these cells
        drops the text into invisible storage."""
        tc = cell._tc
        return bool(tc.get("hMerge") or tc.get("vMerge"))

    def _swap_cell_text_preserving_rpr(self, cell, new_text: str) -> None:
        """Replace a table cell's visible text while keeping the template's
        original run properties (<a:rPr>) intact.

        This is the XML-level alternative to `clear() + add_run + apply_style`,
        which can't express theme colors (`<a:schemeClr>`) or theme font refs
        via python-pptx's Python API. We:

          1. Pick the first <a:p> in the cell's <a:txBody>.
          2. Find its first <a:r>; keep a deep copy of its <a:rPr>.
          3. Remove every <a:r> and <a:br> child from every <a:p> in the cell.
          4. If `new_text` is empty, leave the paragraph empty.
             Otherwise, for each line of `new_text`, build a single <a:r> whose
             <a:rPr> is the preserved copy and whose <a:t> is the line text.
             Additional lines get <a:br/> separators instead of new paragraphs
             so paragraph-level formatting (alignment, bullet removal) stays
             consistent across the lines.
        """
        tc = cell._tc
        txBody = tc.find(f"{{{NS}}}txBody")
        if txBody is None:
            return
        paragraphs = txBody.findall(f"{{{NS}}}p")
        if not paragraphs:
            return
        first_p = paragraphs[0]

        # Find a source <a:rPr> to preserve. Prefer the first <a:r>/<a:rPr>,
        # fall back to <a:endParaRPr> which some templates use when the
        # paragraph is empty.
        preserved_rpr = None
        for p in paragraphs:
            for r in p.findall(f"{{{NS}}}r"):
                rpr = r.find(f"{{{NS}}}rPr")
                if rpr is not None:
                    preserved_rpr = copymod.deepcopy(rpr)
                    break
            if preserved_rpr is not None:
                break
        if preserved_rpr is None:
            for p in paragraphs:
                end_rpr = p.find(f"{{{NS}}}endParaRPr")
                if end_rpr is not None:
                    preserved_rpr = copymod.deepcopy(end_rpr)
                    # endParaRPr uses a different tag — rename its tag to rPr
                    preserved_rpr.tag = f"{{{NS}}}rPr"
                    break

        # Drop every existing run / break from every paragraph in this cell.
        # Keep pPr / endParaRPr — paragraph-level formatting survives.
        for p in paragraphs:
            for child in list(p):
                tag = child.tag.split("}")[-1]
                if tag in ("r", "br", "fld"):
                    p.remove(child)

        if not new_text:
            return  # empty cell — paragraph stays text-less

        # Split new_text into lines; build runs + breaks on the first paragraph.
        lines = new_text.split("\n")
        for i, line in enumerate(lines):
            if i > 0:
                br = etree.SubElement(first_p, f"{{{NS}}}br")
                if preserved_rpr is not None:
                    br.append(copymod.deepcopy(preserved_rpr))
            r = etree.SubElement(first_p, f"{{{NS}}}r")
            if preserved_rpr is not None:
                r.append(copymod.deepcopy(preserved_rpr))
            t = etree.SubElement(r, f"{{{NS}}}t")
            t.text = line

    def _expand_table_columns(self, table, target_cols: int) -> None:
        """
        Grow a table from `len(table.columns)` to `target_cols` columns in place.

        Strategy:
          1. Deep-copy the last <a:gridCol> element for each extra column so the
             new columns inherit styling / width knobs from the rightmost
             existing column.
          2. Deep-copy the last <a:tc> element in every <a:tr> the same number
             of times. Clear the cloned cell's text so the new column arrives
             empty. (Callers fill it afterwards via set_table_data.)
          3. Re-balance column widths so the total table width stays unchanged
             — every column gets `total_width // target_cols` EMU. This keeps
             the table inside its container frame.

        If any existing cell has a gridSpan / rowSpan attribute (merged cell),
        we bail out with a log message — column expansion on merged tables is
        unsafe.
        """
        tbl_elem = table._tbl
        grid = tbl_elem.find(f"{{{NS}}}tblGrid")
        if grid is None:
            logger.warning("PptxEngine: table has no <a:tblGrid>; skipping column expansion")
            return

        grid_cols = grid.findall(f"{{{NS}}}gridCol")
        existing_cols = len(grid_cols)
        if existing_cols == 0:
            logger.warning("PptxEngine: table has no <a:gridCol> entries; skipping column expansion")
            return
        if target_cols <= existing_cols:
            return

        # Bail on merged cells — cloning would break the merge geometry
        rows = tbl_elem.findall(f"{{{NS}}}tr")
        if not rows:
            logger.warning("PptxEngine: table has no <a:tr> rows; skipping column expansion")
            return
        for tr in rows:
            for tc in tr.findall(f"{{{NS}}}tc"):
                if tc.get("gridSpan") or tc.get("rowSpan") or tc.get("hMerge") or tc.get("vMerge"):
                    logger.warning(
                        "PptxEngine: table has merged cells; skipping column expansion "
                        "to avoid corrupting the merge geometry"
                    )
                    return

        # 1) Add gridCol elements. Deep-copy the last one, then strip the
        #    <a:extLst> which carries PowerPoint's <a16:colId val="…"/>. If we
        #    keep it, the clone and the original share the same colId — and
        #    PowerPoint uses that ID for style routing. Duplicate colIds make
        #    PowerPoint render the cloned column under the "last column"
        #    emphasis style (lighter blue, invisible text) even though the
        #    table's tblPr doesn't set lastCol="1". LibreOffice / Mac Preview
        #    ignore the extension, which is why the web preview looked fine.
        last_grid_col = grid_cols[-1]
        for _ in range(target_cols - existing_cols):
            clone_col = copymod.deepcopy(last_grid_col)
            for ext in list(clone_col.findall(f"{{{NS}}}extLst")):
                clone_col.remove(ext)
            grid.append(clone_col)

        # 2) Add tc elements in every row. After cloning, clear text so the new
        #    column arrives empty — the caller's fill loop will populate it.
        #    Also strip any <a:extLst> which may carry <a16:rowId>/<a16:colId>
        #    references that would collide with the original cell's identity.
        for tr in rows:
            tcs = tr.findall(f"{{{NS}}}tc")
            if not tcs:
                continue
            last_tc = tcs[-1]
            for _ in range(target_cols - existing_cols):
                clone = copymod.deepcopy(last_tc)
                # Strip text from paragraphs of the cloned cell
                for p in clone.findall(f".//{{{NS}}}p"):
                    for r in list(p.findall(f"{{{NS}}}r")):
                        p.remove(r)
                # Strip PowerPoint extensions (colId / rowId) to avoid ID
                # collisions with the original column/cell.
                for ext in list(clone.findall(f".//{{{NS}}}extLst")):
                    ext.getparent().remove(ext)
                tr.append(clone)

        # 3) Rebalance widths — equal distribution of the original total width
        try:
            total_w = sum(int(gc.get("w", "0") or 0) for gc in grid_cols)
            if total_w > 0:
                per_col = total_w // target_cols
                for gc in grid.findall(f"{{{NS}}}gridCol"):
                    gc.set("w", str(per_col))
        except Exception as exc:
            logger.debug("PptxEngine: failed to rebalance table column widths: %s", exc)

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
