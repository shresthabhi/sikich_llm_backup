"""Template service — upload, analyze, interpret (chat), and generate documents."""

import re
import json
import uuid
import tempfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from lxml import etree

from core.services.base_service import BaseService
from core.document_generation.template_analyzer import TemplateAnalyzer, AnalysisResult
from core.repositories.template_repository import TemplateRepository
from core.repositories.blob_repository import AzureBlobRepository


PLACEHOLDER_RE = re.compile(r"\{\{([^}]+)\}\}")


def _normalize(s: str) -> str:
    """Normalize smart quotes and whitespace for comparison."""
    return (
        s.replace("\u201c", '"').replace("\u201d", '"')
        .replace("\u2018", "'").replace("\u2019", "'")
        .replace("\u2013", "-").replace("\u2014", "-")
        .strip()
    )


class TemplateService(BaseService):
    """Orchestrates template upload / analysis / chat-based variable filling /
    document generation."""

    def __init__(
        self,
        template_repo: TemplateRepository,
        analyzer: TemplateAnalyzer,
        blob_repo: AzureBlobRepository,
        llm,
        fast_llm=None,
    ):
        super().__init__("template_service")
        self.template_repo = template_repo
        self.analyzer = analyzer
        self.blob_repo = blob_repo
        self.llm = llm  # AzureChatOpenAI (smart model) — used for analysis
        self.fast_llm = fast_llm or llm  # fast model for chat interpretation

    # ------------------------------------------------------------------
    # Template CRUD
    # ------------------------------------------------------------------

    def upload_template(
        self,
        file_bytes: bytes,
        filename: str,
        name: str,
        description: str = "",
    ) -> Dict[str, Any]:
        """Upload a DOCX template, analyse it, store blob + metadata.

        Returns dict with template_id, name, variables, variable_count.
        """
        self._log_operation_start("upload_template", filename=filename)

        template_id = str(uuid.uuid4())
        blob_name = f"docgen-templates/{template_id}/v1.docx"

        # 1. Analyse
        analysis = self.analyzer.analyze_bytes(file_bytes)

        # 2. Upload blob
        self.blob_repo.upload(
            file_bytes,
            blob_name,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

        # 3. Persist metadata
        variables_schema = [v.to_dict() for v in analysis.variables]
        self.template_repo.save(template_id, {
            "name": name,
            "description": description,
            "version": 1,
            "blob_name": blob_name,
            "variables_schema": variables_schema,
            "placeholder_map": analysis.placeholder_map,
            "original_filename": filename,
        })

        self._log_operation_end("upload_template", success=True, template_id=template_id)
        return {
            "template_id": template_id,
            "name": name,
            "description": description,
            "variables": variables_schema,
            "variable_count": len(variables_schema),
        }

    def list_templates(self) -> List[Dict]:
        templates = self.template_repo.list_all()
        return [
            {
                "template_id": t["template_id"],
                "name": t["name"],
                "description": t.get("description", ""),
                "version": t.get("version", 1),
                "variable_count": len(t.get("variables_schema", [])),
                "original_filename": t.get("original_filename", ""),
                "upload_timestamp": t.get("upload_timestamp", ""),
            }
            for t in templates
        ]

    def get_template(self, template_id: str) -> Optional[Dict]:
        return self.template_repo.get(template_id)

    def get_template_preview(
        self,
        template_id: str,
        variables: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict]:
        """Generate a WYSIWYG HTML preview of the template.

        Filled values are rendered into the document via the SAME
        ``_render_filled_document`` pipeline used for download, so the preview
        matches the downloaded ``.docx`` exactly. Any ``{{...}}`` placeholder
        still unfilled is wrapped in a ``<span>`` with ``data-var-id`` so the
        frontend can highlight on click.
        """
        tpl = self.template_repo.get(template_id)
        if not tpl:
            return None

        blob_name = tpl.get("blob_name", "")
        template_bytes = self.blob_repo.download(blob_name)
        if not template_bytes:
            return None

        # Build reverse lookup: raw_placeholder_text -> variable_id
        placeholder_map = tpl.get("placeholder_map", {})
        raw_to_var: Dict[str, str] = {}
        for var_id, raws in placeholder_map.items():
            for raw in raws:
                raw_to_var[raw] = var_id

        # Build set of variable_ids that are table type
        variables_schema = tpl.get("variables_schema", [])
        table_var_ids = {
            v["variable_id"]
            for v in variables_schema
            if v.get("type") == "table"
        }
        conditional_var_ids = {
            v["variable_id"]
            for v in variables_schema
            if v.get("type") == "conditional"
        }

        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
            tmp.write(template_bytes)
            tmp_path = tmp.name

        try:
            doc = Document(tmp_path)

            # WYSIWYG: fill the doc with current values using the SAME pipeline
            # as download. Filled placeholders become plain text / populated
            # tables / included-or-excluded conditional sections; unfilled ones
            # keep their {{...}} and get marked as click-to-highlight spans below.
            if variables:
                self._render_filled_document(
                    doc, variables, variables_schema, placeholder_map
                )

            html_parts: List[str] = []

            # -- Text boxes (cover page) --
            ns_w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            ns_wps = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
            ns = {"w": ns_w, "wps": ns_wps}

            textbox_texts = []
            for txbx in doc.element.body.findall(".//wps:txbx", ns):
                t_nodes = txbx.findall(".//w:t", ns)
                content = "".join(t.text or "" for t in t_nodes)
                if content.strip():
                    textbox_texts.append(content)

            if textbox_texts:
                html_parts.append('<div class="preview-section preview-coverpage">')
                for txt in textbox_texts:
                    marked = self._mark_placeholders(txt, raw_to_var)
                    html_parts.append(f'<div class="preview-textbox">{marked}</div>')
                html_parts.append("</div>")
                html_parts.append('<hr class="preview-divider"/>')

            # Walk body children in XML order so tables render inline.
            # Pre-build lookups from XML elements to high-level objects
            # (constructing Paragraph/Table from raw XML + CT_Body fails
            # because CT_Body lacks .part — we must use the objects that
            # python-docx already created via Document).
            para_by_elem = {p._element: p for p in doc.paragraphs}
            tbl_by_elem = {t._tbl: t for t in doc.tables}

            W_TAG_P = f"{{{ns_w}}}p"
            W_TAG_TBL = f"{{{ns_w}}}tbl"

            in_list = False
            for child in doc.element.body:
                tag_name = child.tag

                if tag_name == W_TAG_P:
                    para = para_by_elem.get(child)
                    if para is None:
                        continue
                    text = para.text.strip()
                    try:
                        style = para.style.name if para.style else ""
                    except Exception:
                        style = ""
                    style_lower = style.lower()
                    is_list = "bulleted" in style_lower or "list" in style_lower

                    if in_list and not is_list:
                        html_parts.append("</ul>")
                        in_list = False

                    if not text:
                        if not is_list:
                            html_parts.append('<div class="preview-spacer"></div>')
                        continue

                    extra_cls = ""
                    inline_style = ""
                    if para.runs:
                        r = para.runs[0]
                        if r.bold:
                            extra_cls += " preview-bold"
                        if r.italic:
                            extra_cls += " preview-italic"
                        if r.font.color and r.font.color.rgb:
                            rgb = str(r.font.color.rgb)
                            inline_style = f' style="color:#{rgb};"'
                        if r.font.size:
                            pt = r.font.size.pt
                            if pt >= 14:
                                extra_cls += " preview-large"
                            elif pt <= 8:
                                extra_cls += " preview-small"

                    marked = self._mark_placeholders(text, raw_to_var)

                    # Check if this paragraph is a table or conditional placeholder
                    para_var_id = self._get_paragraph_var_id(text, raw_to_var)

                    if para_var_id and para_var_id in table_var_ids:
                        # Table placeholder — render a label above the Word table
                        var_label = next(
                            (v["display_name"] for v in variables_schema
                             if v["variable_id"] == para_var_id),
                            "Table",
                        )
                        html_parts.append(
                            f'<div class="preview-table-label" data-var-id="{para_var_id}">'
                            f'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" '
                            f'stroke="currentColor" stroke-width="2">'
                            f'<rect x="3" y="3" width="18" height="18" rx="2"/>'
                            f'<path d="M3 9h18M3 15h18M9 3v18"/></svg>'
                            f' {var_label}</div>'
                        )
                        continue  # The Word table right after renders via W_TAG_TBL

                    if para_var_id and para_var_id in conditional_var_ids:
                        # Conditional placeholder — render as a styled block
                        var_def = next(
                            (v for v in variables_schema
                             if v["variable_id"] == para_var_id),
                            None,
                        )
                        label = var_def["display_name"] if var_def else "Optional Section"
                        desc = var_def.get("description", "") if var_def else ""
                        html_parts.append(
                            f'<div class="preview-conditional-block" data-var-id="{para_var_id}">'
                            f'<div class="preview-conditional-label">'
                            f'<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/></svg>'
                            f' {label}</div>'
                            f'<div class="preview-conditional-desc">{desc}</div></div>'
                        )
                        continue

                    is_section_heading = (
                        "pdparagraphdefault" in style_lower
                        and para.runs
                        and para.runs[0].font.size
                        and para.runs[0].font.size.pt >= 14
                    )

                    if is_section_heading or "heading 1" in style_lower:
                        html_parts.append(
                            f'<h2 class="preview-heading preview-section-heading'
                            f'{extra_cls}"{inline_style}>{marked}</h2>'
                        )
                    elif "heading 2" in style_lower:
                        html_parts.append(
                            f'<h3 class="preview-heading{extra_cls}"'
                            f'{inline_style}>{marked}</h3>'
                        )
                    elif is_list:
                        if not in_list:
                            html_parts.append('<ul class="preview-ul">')
                            in_list = True
                        html_parts.append(
                            f'<li class="preview-list{extra_cls}">{marked}</li>'
                        )
                    else:
                        html_parts.append(
                            f'<p class="preview-para{extra_cls}"'
                            f'{inline_style}>{marked}</p>'
                        )

                elif tag_name == W_TAG_TBL:
                    if in_list:
                        html_parts.append("</ul>")
                        in_list = False

                    table = tbl_by_elem.get(child)
                    if table is None:
                        continue

                    # Find the table placeholder var_id from the preceding paragraph
                    tbl_var_id = ""
                    prev_sib = child.getprevious()
                    if prev_sib is not None:
                        prev_para = para_by_elem.get(prev_sib)
                        if prev_para:
                            tbl_var_id = self._get_paragraph_var_id(
                                prev_para.text.strip(), raw_to_var
                            ) or ""

                    wrapper_attr = f' data-var-id="{tbl_var_id}"' if tbl_var_id else ""
                    html_parts.append(
                        f'<div class="preview-table-wrapper"{wrapper_attr}>'
                        f'<table class="preview-table">'
                    )
                    for ri, row in enumerate(table.rows):
                        html_parts.append("<tr>")
                        cell_tag = "th" if ri == 0 else "td"
                        for cell in row.cells:
                            cell_text = cell.text.strip()
                            import html as html_mod
                            html_parts.append(
                                f"<{cell_tag}>{html_mod.escape(cell_text)}</{cell_tag}>"
                            )
                        html_parts.append("</tr>")
                    html_parts.append("</table></div>")

            if in_list:
                html_parts.append("</ul>")

            html = "\n".join(html_parts)
            return {"html": html, "template_id": template_id}

        finally:
            Path(tmp_path).unlink(missing_ok=True)

    @staticmethod
    def _get_paragraph_var_id(text: str, raw_to_var: Dict[str, str]) -> Optional[str]:
        """If a paragraph is primarily a placeholder block, return its var_id.

        Handles both balanced (single-para) and unbalanced (multi-para start)
        paragraphs.
        """
        from core.document_generation.template_analyzer import extract_brace_blocks
        if "{{" not in text:
            return None

        # Check for unbalanced braces first (multi-paragraph start)
        opens = text.count("{{")
        closes = text.count("}}")
        if opens > closes and text.strip().startswith("{{"):
            # This is the opening paragraph of a multi-line block
            # Match by the start of the text after {{
            raw_start = text[text.index("{{") + 2:].strip()[:30]
            norm_start = _normalize(raw_start)
            for raw, vid in raw_to_var.items():
                if _normalize(raw[:30]) == norm_start:
                    return vid

        blocks = extract_brace_blocks(text)
        if not blocks:
            return None
        inner = blocks[0][2].strip()
        vid = raw_to_var.get(inner)
        if vid:
            return vid
        norm = _normalize(inner[:40])
        for raw, v in raw_to_var.items():
            if _normalize(raw[:40]) == norm:
                return v
        return None

    @staticmethod
    def _mark_placeholders(text: str, raw_to_var: Dict[str, str]) -> str:
        """Replace ``{{raw}}`` with ``<span>`` markers using brace counting.

        Correctly handles nested ``{{inner}}`` inside outer ``{{...}}``.
        Also handles unclosed ``{{`` (multi-paragraph start) and standalone
        ``}}`` (multi-paragraph end).
        """
        import html as html_mod
        from core.document_generation.template_analyzer import extract_brace_blocks

        if "{{" not in text and "}}" not in text:
            return html_mod.escape(text)

        # Handle standalone }} (multi-paragraph end — no {{ on this line)
        if "}}" in text and "{{" not in text:
            escaped = html_mod.escape(text)
            idx = escaped.index("}}")
            return (
                f'<span class="placeholder placeholder-multiline-end">'
                + escaped[:idx + 2]
                + "</span>"
                + escaped[idx + 2:]
            )

        blocks = extract_brace_blocks(text)

        if not blocks:
            # Might be an unclosed {{
            escaped = html_mod.escape(text)
            if "{{" in text and "}}" not in text:
                idx = escaped.index("{{")
                raw_start = text[text.index("{{") + 2:].strip()[:30]
                var_id = "unknown"
                for raw, vid in raw_to_var.items():
                    if raw_start and raw.startswith(raw_start[:15]):
                        var_id = vid
                        break
                return (
                    escaped[:idx]
                    + f'<span class="placeholder placeholder-multiline-start" data-var-id="{var_id}">'
                    + escaped[idx:]
                    + "</span>"
                )
            return escaped

        # Build result by interleaving non-block text and marked blocks
        result_parts = []
        last_end = 0
        for start, end, inner in blocks:
            # Text before this block
            if start > last_end:
                result_parts.append(html_mod.escape(text[last_end:start]))

            # Find var_id for this block
            inner_stripped = inner.strip()
            var_id = raw_to_var.get(inner_stripped, "unknown")
            if var_id == "unknown":
                # Try partial match for long conditional/table blocks
                for raw, vid in raw_to_var.items():
                    if inner_stripped.startswith(raw[:30]) or raw.startswith(inner_stripped[:30]):
                        var_id = vid
                        break

            escaped_inner = html_mod.escape(inner)
            result_parts.append(
                f'<span class="placeholder" data-var-id="{var_id}">'
                f'{{{{{escaped_inner}}}}}</span>'
            )
            last_end = end

        # Text after last block
        if last_end < len(text):
            result_parts.append(html_mod.escape(text[last_end:]))

        return "".join(result_parts)

    def delete_template(self, template_id: str) -> bool:
        tpl = self.template_repo.get(template_id)
        if not tpl:
            return False
        # Delete blob
        blob_name = tpl.get("blob_name", "")
        if blob_name:
            try:
                self.blob_repo.delete(blob_name)
            except Exception as e:
                self.logger.warning(f"Blob delete failed for {blob_name}: {e}")
        # Delete metadata
        return self.template_repo.delete(template_id)

    def update_variable_schema(
        self, template_id: str, overrides: List[Dict]
    ) -> Optional[Dict]:
        """Apply user edits to the variable schema (labels, types, required, etc).

        ``overrides`` is a list of partial variable dicts keyed by variable_id.
        """
        tpl = self.template_repo.get(template_id)
        if not tpl:
            return None

        schema = tpl.get("variables_schema", [])
        by_id = {v["variable_id"]: v for v in schema}

        for override in overrides:
            vid = override.get("variable_id")
            if vid and vid in by_id:
                by_id[vid].update(override)

        updated_schema = list(by_id.values())
        return self.template_repo.update(template_id, {"variables_schema": updated_schema})

    # ------------------------------------------------------------------
    # Chat-based variable interpretation
    # ------------------------------------------------------------------

    def interpret_message(
        self,
        template_id: str,
        message: str,
        current_variables: Dict[str, Any],
        chat_history: Optional[List[Dict]] = None,
    ) -> Dict[str, Any]:
        """Interpret a user message in the context of a template's variable
        schema, extracting values and mapping them to variables.

        Returns:
            {response, updated_variables, newly_filled}
        """
        tpl = self.template_repo.get(template_id)
        if not tpl:
            raise ValueError(f"Template not found: {template_id}")

        variables_schema = tpl.get("variables_schema", [])
        updated = deepcopy(current_variables)

        # Build a compact schema description for the LLM
        var_lines = []
        for v in variables_schema:
            status = "FILLED" if current_variables.get(v["variable_id"]) else "EMPTY"
            filled_val = current_variables.get(v["variable_id"], "")
            line = (
                f"- {v['variable_id']} ({v['type']}, "
                f"{'required' if v.get('required') else 'optional'}): "
                f"{v['description']}  "
                f"[Status: {status}"
            )
            if filled_val:
                line += f", Current value: \"{filled_val}\""
            line += "]"
            if v.get("options"):
                line += f"  Options: {v['options']}"
            if v.get("format_hint"):
                line += f"  Format: {v['format_hint']}"
            var_lines.append(line)

        schema_block = "\n".join(var_lines)

        # Build a map: conditional variable_id → list of contained variable display names
        # so the LLM can understand which nested vars are inside which conditional block
        conditional_context_lines = []
        id_to_display = {v["variable_id"]: v["display_name"] for v in variables_schema}
        for v in variables_schema:
            if v.get("type") == "conditional" and v.get("contained_variables"):
                contained_names = [id_to_display.get(c, c) for c in v["contained_variables"]]
                conditional_context_lines.append(
                    f"  {v['variable_id']} contains: {', '.join(contained_names)}"
                )
        conditional_context = (
            "\nCONDITIONAL BLOCKS (variables nested inside these conditionals):\n"
            + "\n".join(conditional_context_lines)
            if conditional_context_lines else ""
        )

        filled_count = sum(1 for v in variables_schema if current_variables.get(v["variable_id"]))
        total = len(variables_schema)
        required_empty = [
            v["display_name"]
            for v in variables_schema
            if v.get("required") and not current_variables.get(v["variable_id"])
        ]

        # Build chat history context
        history_block = ""
        if chat_history:
            history_lines = []
            for msg in chat_history[-6:]:  # last 6 messages for context
                role = msg.get("role", "user")
                content = msg.get("content", "")
                history_lines.append(f"{role}: {content}")
            history_block = "\nRecent conversation:\n" + "\n".join(history_lines) + "\n"

        today = datetime.now().strftime("%B %d, %Y")
        prompt = f"""You are a helpful assistant guiding a user to fill out template variables for document generation.
Today's date is {today}.

TEMPLATE: {tpl.get('name', 'Untitled')}
DESCRIPTION: {tpl.get('description', '')}

VARIABLE SCHEMA (current state):
{schema_block}
{conditional_context}
Progress: {filled_count}/{total} variables filled.
Required variables still empty: {required_empty if required_empty else 'None — all required variables are filled!'}
{history_block}
USER MESSAGE: {message}

INSTRUCTIONS:
1. Extract ANY variable values from the user's message and map them to the correct variable_id. CRITICAL: Do NOT skip optional variables if the user explicitly provides a value for them — extract ALL values the user mentions, whether the variable is required or optional.
2. For currency values, extract just the numeric amount (e.g., "$5,000" → "5000" or "$5,000" depending on format_hint).
3. For dates, standardize to a readable format.
4. For "choice" type variables, match the user's input to one of the available options.
5. For "conditional" type variables, interpret yes/no/include/exclude intent (e.g. "Include" → "yes", "Exclude" → "no"). See CONDITIONAL BLOCKS above for which nested variables live inside each conditional. CRITICAL: When a conditional block contains nested variables (listed under CONDITIONAL BLOCKS), and the user provides values for those nested variables, you MUST:
   a. Set the nested variable's value (e.g., sow_end_date = "December 31, 2025")
   b. AND set the parent conditional to "yes" (because the user is implicitly including that section by providing its data)
   Example: if sow_term (conditional) contains sow_end_date, and user says "SOW End Date: Dec 31, 2025", fill sow_end_date = "December 31, 2025" AND sow_term = "yes".
6. For "text" type table variables: the user may provide table data as a markdown table, a list, or in descriptive sentences. Parse this into a JSON object with keys "headers" (list of column names) and "rows" (list of lists). Example:
   Input: "| Name | Office | Email |\n| John | NYC | john@co.com |"
   Value: {{"headers": ["Name", "Office", "Email"], "rows": [["John", "NYC", "john@co.com"]]}}
   If the user describes the data in sentences (e.g., "the team includes John from NYC, email john@co.com"), structure it the same way.
7. Each variable_id must receive its OWN distinct value. NEVER copy the same value into two different variables (e.g. do not put the same text in both a "record type" field and a "record count" field). If the user gave a value for only one variable, fill ONLY that variable and leave the others EMPTY — do not guess or mirror values across fields.
8. For table variables, include ONLY the rows the user actually provided. NEVER duplicate, repeat, or pad rows to fill space. If the user gave two rows, return exactly two rows.
9. NUMBER-WORD NORMALIZATION: when a value is a count or a numeric quantity, normalize spelled-out numbers to digits ("three" → "3", "four" → "4", "twenty" → "20"). Use the variable's description / column name to judge intent: a "record count" or "number of X" field is count-like → store "3" not "three". A plain free-text field that merely happens to contain a number-word stays as the user wrote it. Always store the result as a string.
10. ORDERED ROW FILL: when the user gives a sequence of values for one table column (e.g. "record types are 30, 50, 60"), fill the table's `rows` in the SAME order given — first value → first row, second → second row, and so on. One value per row for that column.

Return a JSON object with exactly these keys:
- "response": Your natural language response to the user. Confirm what you filled, and ask about the next unfilled variables. Be conversational and brief. If all required variables are filled, congratulate them and suggest they can generate the document or fill optional variables.
- "updated_variables": A dict mapping variable_id → value for ALL variables that now have values (both previously filled AND newly extracted). Only include variables that have values. For table variables, the value MUST be a JSON object with "headers" and "rows" keys.
- "newly_filled": A list of variable_id strings for variables you just extracted from this message.

{"If most required variables are filled and several messages have passed without progress on the remaining ones, suggest that the user can generate the document with the current information." if len(required_empty) <= 3 and filled_count > 0 else ""}

Return ONLY the JSON object, no markdown fences."""

        # Use the smart model: complex multi-variable + table/conditional
        # extraction (some uploaded templates have 20+ variables). The fast
        # model copies values across fields and chokes on paste-everything
        # messages, returning malformed JSON.
        def _invoke_and_parse(p: str) -> Dict[str, Any]:
            response = self.llm.invoke(p)
            content = response.content.strip()
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)
            return json.loads(content)

        try:
            parsed = _invoke_and_parse(prompt)
        except Exception as first_err:
            # One retry with a stricter JSON-only nudge before giving up.
            self.logger.warning(f"interpret_message: first parse failed ({first_err}); retrying")
            try:
                retry_prompt = (
                    prompt
                    + "\n\nIMPORTANT: Your previous reply was not valid JSON. "
                    "Return ONLY a single valid JSON object with the keys "
                    "\"response\", \"updated_variables\", and \"newly_filled\". "
                    "No prose, no markdown fences."
                )
                parsed = _invoke_and_parse(retry_prompt)
            except Exception as second_err:
                self.logger.error(f"interpret_message failed after retry: {second_err}", exc_info=True)
                return {
                    "response": (
                        "I couldn't reliably read that. Try giving the values one "
                        "at a time, or as 'Field name: value' pairs, and I'll fill them in."
                    ),
                    "updated_variables": current_variables,
                    "newly_filled": [],
                }

        # ---- Sanitize the LLM output before trusting it ----
        valid_ids = {v["variable_id"] for v in variables_schema}
        table_ids = {v["variable_id"] for v in variables_schema if v.get("type") == "table"}

        raw_updated = parsed.get("updated_variables") or current_variables
        sanitized: Dict[str, Any] = {}
        dropped_unknown: List[str] = []
        for vid, val in raw_updated.items():
            if vid not in valid_ids:
                dropped_unknown.append(vid)
                continue
            if vid in table_ids:
                cleaned = self._sanitize_table_value(val)
                if cleaned is None:
                    continue
                val = cleaned
            sanitized[vid] = val

        if dropped_unknown:
            self.logger.warning(
                f"interpret_message: dropped unknown variable_ids not in schema: {dropped_unknown}"
            )

        # ---- Chat-overwrite conflict detection ----
        # If chat proposes a DIFFERENT value for a variable that was ALREADY
        # filled, do NOT auto-apply it. Surface it as a conflict so the user can
        # Accept/Reject per variable in the UI. Brand-new and unchanged values
        # still apply immediately. (Manual sidebar edits bypass this entirely —
        # they never route through interpret_message.)
        conflicts: List[Dict[str, Any]] = []
        applied: Dict[str, Any] = {}
        for vid, new_val in sanitized.items():
            old_val = current_variables.get(vid)
            if old_val not in (None, "", {}, []) and not self._values_equal(old_val, new_val):
                conflicts.append({
                    "variable_id": vid,
                    "display_name": id_to_display.get(vid, vid),
                    "old_value": old_val,
                    "new_value": new_val,
                })
            else:
                applied[vid] = new_val

        # Carry forward previously-filled values that chat didn't touch, so the
        # returned updated_variables stays a complete picture of filled state.
        merged = deepcopy(current_variables)
        merged.update(applied)
        sanitized = merged

        conflict_ids = {c["variable_id"] for c in conflicts}
        newly_filled = [
            vid for vid in (parsed.get("newly_filled") or [])
            if vid in valid_ids and vid in applied and vid not in conflict_ids
        ]

        # Detect identical non-trivial values across distinct variables — the
        # "Record Type == Record Count repeated with same info" bug. Per spec,
        # keep both values but warn the user in the chat response.
        value_to_ids: Dict[str, List[str]] = {}
        for vid, val in sanitized.items():
            if isinstance(val, str) and len(val.strip()) >= 3:
                value_to_ids.setdefault(_normalize(val).lower(), []).append(vid)
        dup_groups = [ids for ids in value_to_ids.values() if len(ids) > 1]

        response_text = parsed.get("response", "I couldn't understand that. Could you try rephrasing?")
        if dup_groups:
            warnings = []
            for ids in dup_groups:
                names = [id_to_display.get(i, i) for i in ids]
                warnings.append(
                    f"⚠️ {', '.join(names)} currently have the same value — "
                    f"please verify that's intentional before generating."
                )
            response_text = response_text.rstrip() + "\n\n" + "\n".join(warnings)

        return {
            "response": response_text,
            "updated_variables": sanitized,
            "newly_filled": newly_filled,
            "conflicts": conflicts,
        }

    @staticmethod
    def _values_equal(a: Any, b: Any) -> bool:
        """Compare two variable values for equality, tolerant of scalar vs
        table shapes and whitespace/smart-quote differences in strings."""
        if isinstance(a, dict) or isinstance(b, dict):
            return a == b
        if isinstance(a, list) or isinstance(b, list):
            return a == b
        return _normalize(str(a)).lower() == _normalize(str(b)).lower()

    @staticmethod
    def _sanitize_table_value(val: Any) -> Optional[Dict[str, Any]]:
        """Validate and clean a table variable value into {headers, rows}.

        Drops malformed values, removes empty rows, and dedupes identical
        rows (the LLM sometimes repeats rows to 'fill' a table).
        """
        if not isinstance(val, dict):
            return None
        headers = val.get("headers")
        rows = val.get("rows")
        if not isinstance(headers, list) or not isinstance(rows, list):
            return None

        seen = set()
        deduped: List[Any] = []
        for row in rows:
            if not isinstance(row, list):
                continue
            key = tuple(str(c).strip() for c in row)
            if all(c == "" for c in key):
                continue
            if key in seen:
                continue
            seen.add(key)
            deduped.append(row)

        return {"headers": headers, "rows": deduped}

    # ------------------------------------------------------------------
    # Document generation
    # ------------------------------------------------------------------

    def generate_from_template(
        self,
        template_id: str,
        variables: Dict[str, Any],
        allow_partial: bool = False,
    ) -> Dict[str, Any]:
        """Generate a document by replacing {{...}} placeholders with user values.

        Args:
            template_id: UUID of the template.
            variables: Mapping of variable_id → user value.
            allow_partial: If True, unfilled placeholders are left as-is.

        Returns:
            {success, filename, blob_url, unfilled_variables} or {success, error}.
        """
        self._log_operation_start("generate_from_template", template_id=template_id)

        tpl = self.template_repo.get(template_id)
        if not tpl:
            return {"success": False, "error": f"Template not found: {template_id}"}

        schema = tpl.get("variables_schema", [])
        placeholder_map = tpl.get("placeholder_map", {})

        # Validate required variables
        unfilled = []
        for v in schema:
            if v.get("required") and not variables.get(v["variable_id"]):
                unfilled.append(v["variable_id"])

        if unfilled and not allow_partial:
            return {
                "success": False,
                "error": f"Missing required variables: {', '.join(unfilled)}",
                "unfilled_variables": unfilled,
            }

        # Download template blob
        blob_name = tpl["blob_name"]
        template_bytes = self.blob_repo.download(blob_name)
        if not template_bytes:
            return {"success": False, "error": "Template file not found in storage"}

        # Write to temp, process, write result
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp_in:
            tmp_in.write(template_bytes)
            tmp_in_path = tmp_in.name

        try:
            doc = Document(tmp_in_path)

            # Fill all placeholders via the SHARED renderer (same core the
            # preview uses, guaranteeing the download looks exactly like the
            # preview).
            self._render_filled_document(doc, variables, schema, placeholder_map)

            # Save result
            with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp_out:
                doc.save(tmp_out.name)
                tmp_out_path = tmp_out.name

            # Generate short output filename. Fall back to the template name
            # when company_name isn't part of this template's schema (e.g. the
            # Archive Requirement Gathering template has no company_name var).
            date_part = datetime.now().strftime("%Y%m%d")
            client_name = variables.get("company_name")
            if client_name:
                base = "_".join(str(client_name).split()[:2]).replace(",", "")
                prefix = "SOW"
            else:
                tpl_name = tpl.get("name", "Document")
                base = "_".join(str(tpl_name).split()[:3]).replace(",", "")
                base = re.sub(r"[^A-Za-z0-9_]", "", base) or "Document"
                prefix = "Doc"
            sow_num = variables.get("sow_number", "")
            if sow_num:
                output_filename = f"{prefix}_{base}_{sow_num}_{date_part}.docx"
            else:
                output_filename = f"{prefix}_{base}_{date_part}.docx"

            # Upload to blob
            with open(tmp_out_path, "rb") as f:
                output_bytes = f.read()

            output_blob = f"generated/{output_filename}"
            self.blob_repo.upload(
                output_bytes,
                output_blob,
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )

            blob_url = self.blob_repo.generate_sas_url(output_blob, expiry_hours=24)

            self._log_operation_end("generate_from_template", success=True)
            return {
                "success": True,
                "filename": output_filename,
                "blob_url": blob_url,
                "template_id": template_id,
                "generation_date": datetime.now(timezone.utc).isoformat(),
                "variables_used": variables,
                "unfilled_variables": unfilled,
            }

        except Exception as e:
            self.logger.error(f"Document generation failed: {e}", exc_info=True)
            return {"success": False, "error": str(e)}
        finally:
            Path(tmp_in_path).unlink(missing_ok=True)
            if "tmp_out_path" in locals():
                Path(tmp_out_path).unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # Replacement helpers
    # ------------------------------------------------------------------

    def _render_filled_document(
        self,
        doc: Document,
        variables: Dict[str, Any],
        schema: List[Dict],
        placeholder_map: Dict[str, List[str]],
    ) -> None:
        """Fill every ``{{...}}`` placeholder in ``doc`` in place.

        This is the SINGLE fill pipeline shared by both ``generate_from_template``
        (which then saves the result as ``.docx``) and ``get_template_preview``
        (which then renders HTML from the filled doc). Sharing it is what
        guarantees the downloaded document looks exactly like the preview.

        Variables with no value are left untouched, so their ``{{...}}``
        placeholders survive — the preview renders those as click-to-highlight
        spans, and partial generation leaves them per template intent.
        """
        # Some templates embed table placeholders DIRECTLY inside the cells of a
        # static Word table (one ``{{Col}}`` per row), rather than as a single
        # placeholder paragraph followed by an empty table. Fill those in place
        # (positionally, with dynamic row growth) and exclude them from the
        # adjacent-table path so they are not wiped.
        intable_handled = self._fill_intable_table_vars(
            doc, variables, schema, placeholder_map
        )
        eff_placeholder_map = {
            k: v for k, v in placeholder_map.items() if k not in intable_handled
        }

        replacement_map = self._build_replacement_map(
            variables, schema, eff_placeholder_map
        )

        # Build table value map for table placeholders
        table_values: Dict[str, Any] = {}
        for var_id, raw_texts in eff_placeholder_map.items():
            val = variables.get(var_id)
            if isinstance(val, dict) and "headers" in val and "rows" in val:
                for raw in raw_texts:
                    table_values["{{" + raw + "}}"] = val

        # Multi-paragraph replacements FIRST (before single-para, to avoid
        # offset corruption from inner placeholder replacements)
        self._replace_multiline_paragraphs(doc, replacement_map, table_values)

        # Then single-paragraph placeholders
        for para in doc.paragraphs:
            self._replace_in_paragraph(para, replacement_map, schema, variables)

        # Replace in tables
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        self._replace_in_paragraph(para, replacement_map, schema, variables)

        # Replace in headers/footers
        for section in doc.sections:
            if section.header:
                for para in section.header.paragraphs:
                    self._replace_in_paragraph(para, replacement_map, schema, variables)
            if section.footer:
                for para in section.footer.paragraphs:
                    self._replace_in_paragraph(para, replacement_map, schema, variables)

        # Replace in text boxes (Word shapes)
        self._replace_in_textboxes(doc, replacement_map)

    def _build_replacement_map(
        self,
        variables: Dict[str, Any],
        schema: List[Dict],
        placeholder_map: Dict[str, List[str]],
    ) -> Dict[str, str]:
        """Build a map from full placeholder string (e.g. '{{Company Name}}')
        to the user's replacement value."""
        result: Dict[str, str] = {}
        schema_by_id = {v["variable_id"]: v for v in schema}

        for var_id, raw_texts in placeholder_map.items():
            value = variables.get(var_id)
            if value is None:
                continue

            var_def = schema_by_id.get(var_id, {})
            var_type = var_def.get("type", "string")

            # For conditional variables, handle include/exclude
            if var_type == "conditional":
                # value should be truthy/falsy or "yes"/"no"
                include = str(value).lower() in ("true", "yes", "1", "include")
                for raw in raw_texts:
                    full = "{{" + raw + "}}"
                    if include:
                        # Strip the {{ }} wrapper, keep inner text
                        result[full] = raw
                    else:
                        # Mark for removal (empty string — paragraph removal handled separately)
                        result[full] = ""
            elif var_type == "table" or (isinstance(value, dict) and "headers" in value):
                # Table value — store dict in replacement map (handled specially by _replace_in_paragraph)
                for raw in raw_texts:
                    full = "{{" + raw + "}}"
                    result[full] = value
            else:
                str_value = str(value)
                for raw in raw_texts:
                    full = "{{" + raw + "}}"
                    result[full] = str_value

        return result

    def _replace_in_paragraph(
        self,
        para,
        replacement_map: Dict[str, str],
        schema: List[Dict],
        variables: Dict[str, Any],
    ) -> None:
        """Replace {{...}} placeholders in a paragraph using brace-counting."""
        from core.document_generation.template_analyzer import extract_brace_blocks

        full_text = "".join(run.text for run in para.runs)
        if "{{" not in full_text:
            return

        # Check if braces are balanced (skip multi-paragraph blocks)
        opens = full_text.count("{{")
        closes = full_text.count("}}")
        if opens != closes:
            return  # Multi-paragraph block — handled by _replace_multiline_paragraphs

        # Use brace counting to find all blocks
        blocks = extract_brace_blocks(full_text)
        if not blocks:
            return

        # Check for conditional exclusion (entire paragraph is one placeholder that's excluded)
        if len(blocks) == 1:
            inner = blocks[0][2].strip()
            full_key = "{{" + inner + "}}"
            replacement = replacement_map.get(full_key)
            if replacement == "":
                # Check if paragraph is mostly just this placeholder
                remaining = full_text[:blocks[0][0]] + full_text[blocks[0][1]:]
                if not remaining.strip():
                    for run in para.runs:
                        run.text = ""
                    return

        # Perform replacements using brace-counted blocks (right-to-left)
        new_text = full_text
        for start, end, inner in reversed(blocks):
            inner_stripped = inner.strip()
            full_key = "{{" + inner_stripped + "}}"
            replacement = replacement_map.get(full_key)

            # Normalized exact match
            if replacement is None:
                norm_inner = _normalize(inner_stripped)
                for key, val in replacement_map.items():
                    if _normalize(key[2:-2]) == norm_inner:
                        replacement = val
                        break

            # Partial match for long keys
            if replacement is None:
                for key, val in replacement_map.items():
                    key_inner = key[2:-2].strip()
                    if _normalize(key_inner[:30]) == _normalize(inner_stripped[:30]):
                        replacement = val
                        break

            if replacement is not None:
                if isinstance(replacement, dict) and "headers" in replacement:
                    # Table value — populate adjacent Word table, clear this paragraph
                    self._populate_adjacent_table(para, replacement)
                    for run in para.runs:
                        run.text = ""
                    return
                if isinstance(replacement, str):
                    new_text = new_text[:start] + replacement + new_text[end:]

        if new_text == full_text:
            return  # nothing changed

        # Redistribute text across runs, preserving formatting
        self._redistribute_text(para.runs, new_text)

    @staticmethod
    def _populate_adjacent_table(para, table_data: Dict) -> None:
        """Find the Word table immediately after ``para`` in the XML and
        populate it with ``table_data`` rows, preserving header formatting."""
        W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        tbl_elem = para._element.getnext()
        if tbl_elem is None or not tbl_elem.tag.endswith("}tbl"):
            return  # No adjacent table

        from docx.table import Table as DocxTable
        # We can't construct DocxTable from tbl_elem + body because of the .part issue.
        # Instead, manipulate the XML directly.
        rows_data = table_data.get("rows", [])
        if not rows_data:
            return

        # Find all <w:tr> in the table
        tr_elements = tbl_elem.findall(f"{{{W_NS}}}tr")
        if len(tr_elements) < 2:
            return  # Need at least header + 1 data row

        # Keep header row (tr_elements[0]), use tr_elements[1] as template row
        template_tr = tr_elements[1]

        # Remove all existing data rows (keep header)
        for tr in tr_elements[1:]:
            tbl_elem.remove(tr)

        # Add new rows by cloning the template
        from copy import deepcopy
        from lxml import etree as _etree

        for row_data in rows_data:
            new_tr = deepcopy(template_tr)
            tc_elements = new_tr.findall(f"{{{W_NS}}}tc")
            for ci, val in enumerate(row_data):
                if ci < len(tc_elements):
                    tc = tc_elements[ci]
                    p_elems = tc.findall(f"{{{W_NS}}}p")
                    if not p_elems:
                        # Create a paragraph
                        p_elem = _etree.SubElement(tc, f"{{{W_NS}}}p")
                    else:
                        p_elem = p_elems[0]

                    r_elems = p_elem.findall(f"{{{W_NS}}}r")
                    if r_elems:
                        # Has a run — find or create <w:t>
                        t_elems = r_elems[0].findall(f"{{{W_NS}}}t")
                        if t_elems:
                            t_elems[0].text = str(val)
                        else:
                            t_elem = _etree.SubElement(r_elems[0], f"{{{W_NS}}}t")
                            t_elem.text = str(val)
                            t_elem.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    else:
                        # No run — create <w:r><w:t>
                        r_elem = _etree.SubElement(p_elem, f"{{{W_NS}}}r")
                        t_elem = _etree.SubElement(r_elem, f"{{{W_NS}}}t")
                        t_elem.text = str(val)

            tbl_elem.append(new_tr)

    def _fill_intable_table_vars(
        self,
        doc,
        variables: Dict[str, Any],
        schema: List[Dict],
        placeholder_map: Dict[str, List[str]],
    ) -> set:
        """Fill table variables whose ``{{...}}`` placeholders sit INSIDE the
        cells of an existing Word table (one placeholder per data row), e.g. a
        static ``Record Types | Record Count`` table.

        For each such physical table the data rows are grown/shrunk to match the
        longest filled column, then each cell is filled positionally
        (``row i`` cell ← ``rows[i][col]``). Columns whose variable has no value
        keep their ``{{...}}`` placeholder so the preview still shows them.

        Returns the set of ``variable_id`` handled here so the caller excludes
        them from the adjacent-table replacement path (which would otherwise wipe
        the placeholder).
        """
        from copy import deepcopy

        W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        T_TAG = f"{{{W_NS}}}t"
        TC_TAG = f"{{{W_NS}}}tc"

        schema_by_id = {v["variable_id"]: v for v in schema}

        # Map full placeholder key -> (var_id, column_index within the variable).
        key_to_varcol: Dict[str, tuple] = {}
        for var_id, raws in placeholder_map.items():
            vd = schema_by_id.get(var_id, {})
            if vd.get("type") != "table":
                continue
            for raw in raws:
                key_to_varcol.setdefault("{{" + raw + "}}", (var_id, 0))

        if not key_to_varcol:
            return set()

        def _row_rows(var_id: str):
            val = variables.get(var_id)
            if isinstance(val, dict) and isinstance(val.get("rows"), list):
                return val["rows"]
            return None

        def _tc_text(tc) -> str:
            return "".join(t.text or "" for t in tc.iter(T_TAG))

        def _set_tc_text(tc, value: str) -> None:
            t_elems = list(tc.iter(T_TAG))
            if not t_elems:
                return
            t_elems[0].text = value
            for extra in t_elems[1:]:
                extra.text = ""

        handled: set = set()

        for table in doc.tables:
            tbl = table._tbl
            trs = tbl.findall(f"{{{W_NS}}}tr")

            # Indices of data rows that contain at least one table placeholder.
            ph_indices = [
                i
                for i, tr in enumerate(trs)
                if any(k in _tc_text(tr) for k in key_to_varcol)
            ]
            if not ph_indices:
                continue

            template_tr = trs[ph_indices[0]]

            # Map column position -> placeholder key (from the template row).
            tcs = template_tr.findall(TC_TAG)
            col_key: Dict[int, str] = {}
            for ci, tc in enumerate(tcs):
                txt = _tc_text(tc)
                match = next((k for k in key_to_varcol if k in txt), None)
                if match:
                    col_key[ci] = match

            if not col_key:
                continue

            # Variables present in this physical table.
            vars_here = {key_to_varcol[k][0] for k in col_key.values()}
            filled = {vid: _row_rows(vid) for vid in vars_here if _row_rows(vid) is not None}

            if not filled:
                # Nothing filled — leave placeholders so the preview shows them.
                continue

            target_n = max((len(rows) for rows in filled.values()), default=0)
            if target_n == 0:
                continue

            handled.update(vars_here)

            anchor = (
                trs[ph_indices[-1] + 1]
                if ph_indices[-1] + 1 < len(trs)
                else None
            )

            # Remove the original placeholder data rows.
            for i in ph_indices:
                tbl.remove(trs[i])

            # Build & insert ``target_n`` filled rows in place.
            for ri in range(target_n):
                new_tr = deepcopy(template_tr)
                new_tcs = new_tr.findall(TC_TAG)
                for ci, key in col_key.items():
                    if ci >= len(new_tcs):
                        continue
                    var_id, col = key_to_varcol[key]
                    rows = variables.get(var_id, {}).get("rows") if isinstance(
                        variables.get(var_id), dict
                    ) else None
                    if rows is None:
                        # No value for this column — keep the placeholder.
                        continue
                    cell_val = ""
                    if ri < len(rows):
                        row = rows[ri]
                        if isinstance(row, list):
                            cell_val = str(row[col]) if col < len(row) else ""
                        else:
                            cell_val = str(row)
                    _set_tc_text(new_tcs[ci], cell_val)
                if anchor is not None:
                    anchor.addprevious(new_tr)
                else:
                    tbl.append(new_tr)

        return handled

    @staticmethod
    def _redistribute_text(runs, new_text: str) -> None:
        """Distribute ``new_text`` across existing runs.

        Strategy: put the entire new text into the first run and clear the rest.
        This preserves the first run's formatting (font, size, color, bold,
        etc.) for the replaced content.
        """
        if not runs:
            return
        runs[0].text = new_text
        for run in runs[1:]:
            run.text = ""

    def _replace_in_textboxes(self, doc: Document, replacement_map: Dict[str, str]) -> None:
        """Replace {{...}} placeholders inside Word text boxes using brace counting."""
        from core.document_generation.template_analyzer import extract_brace_blocks

        W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        WPS_NS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
        ns = {"w": W_NS, "wps": WPS_NS}

        xml_roots = [doc.element.body]
        for section in doc.sections:
            xml_roots.append(section.header._element)
            xml_roots.append(section.footer._element)

        for root in xml_roots:
            for txbx in root.findall(".//wps:txbx", ns):
                for w_p in txbx.findall(".//w:p", ns):
                    t_nodes = w_p.findall(".//w:t", ns)
                    if not t_nodes:
                        continue
                    full_text = "".join(t.text or "" for t in t_nodes)
                    if "{{" not in full_text:
                        continue

                    blocks = extract_brace_blocks(full_text)
                    if not blocks:
                        continue

                    new_text = full_text
                    for start, end, inner in reversed(blocks):
                        inner_stripped = inner.strip()
                        replacement = None

                        # Exact match
                        full_key = "{{" + inner_stripped + "}}"
                        replacement = replacement_map.get(full_key)

                        # Normalized match
                        if replacement is None:
                            norm = _normalize(inner_stripped)
                            for key, val in replacement_map.items():
                                if _normalize(key[2:-2]) == norm:
                                    replacement = val
                                    break

                        if replacement is not None and isinstance(replacement, str):
                            new_text = new_text[:start] + replacement + new_text[end:]

                    if new_text != full_text:
                        t_nodes[0].text = new_text
                        for t in t_nodes[1:]:
                            t.text = ""

    def _replace_multiline_paragraphs(
        self,
        doc: Document,
        replacement_map: Dict[str, str],
        table_values: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Handle placeholders that span multiple paragraphs using brace counting.

        Uses the same ``extract_brace_blocks`` logic as the analyzer to find
        multi-paragraph ``{{ }}`` blocks, then replaces or removes them.
        """
        from docx.shared import Pt
        from core.document_generation.template_analyzer import extract_brace_blocks

        paragraphs = doc.paragraphs
        table_values = table_values or {}

        # Build combined text with paragraph separators
        PARA_SEP = "\n<<PARA>>\n"
        para_texts = ["".join(run.text for run in p.runs) for p in paragraphs]
        combined = PARA_SEP.join(para_texts)

        blocks = extract_brace_blocks(combined)

        for start_pos, end_pos, inner in blocks:
            start_para = combined[:start_pos].count("<<PARA>>")
            end_para = combined[:end_pos].count("<<PARA>>")

            # Only handle multi-paragraph blocks here (single-para handled by _replace_in_paragraph)
            if start_para == end_para:
                continue

            # Clean <<PARA>> markers from inner text (same as analyzer does)
            inner_stripped = inner.replace("<<PARA>>", " ").strip()
            inner_stripped = " ".join(inner_stripped.split())
            full_key = "{{" + inner_stripped + "}}"

            # Try exact match first
            replacement = replacement_map.get(full_key)
            tbl_data = table_values.get(full_key)

            # Normalized match (smart quotes, dashes differ between Word and stored keys)
            if replacement is None and tbl_data is None:
                norm_inner = _normalize(inner_stripped)
                for key, val in replacement_map.items():
                    if _normalize(key[2:-2]) == norm_inner:
                        replacement = val
                        break
                for key, val in table_values.items():
                    if _normalize(key[2:-2]) == norm_inner:
                        tbl_data = val
                        break

            # Partial key matching for long blocks
            if replacement is None and tbl_data is None:
                for key, val in replacement_map.items():
                    key_inner = key[2:-2].strip()
                    if _normalize(key_inner[:40]) == _normalize(inner_stripped[:40]):
                        replacement = val
                        break
                for key, val in table_values.items():
                    key_inner = key[2:-2].strip()
                    if _normalize(key_inner[:40]) == _normalize(inner_stripped[:40]):
                        tbl_data = val
                        break

            if tbl_data and isinstance(tbl_data, dict):
                headers = tbl_data.get("headers", [])
                rows = tbl_data.get("rows", [])
                if headers:
                    # Find the Word table right after the placeholder in XML
                    # and populate it, rather than creating a new one
                    W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
                    tbl_elem = None
                    for j in range(start_para, min(end_para + 2, len(paragraphs))):
                        next_sib = paragraphs[j]._element.getnext()
                        if next_sib is not None and next_sib.tag == f"{{{W_NS}}}tbl":
                            tbl_elem = next_sib
                            break

                    if tbl_elem is not None:
                        # Use existing Word table — populate with data
                        from docx.table import Table as DocxTable
                        existing_tbl = None
                        for t in doc.tables:
                            if t._tbl is tbl_elem:
                                existing_tbl = t
                                break

                        if existing_tbl:
                            # Remove all data rows (keep header)
                            while len(existing_tbl.rows) > 1:
                                existing_tbl._tbl.remove(existing_tbl.rows[-1]._tr)
                            # Add data rows
                            for row_data in rows:
                                new_row = existing_tbl.add_row()
                                for ci, val in enumerate(row_data):
                                    if ci < len(new_row.cells):
                                        new_row.cells[ci].text = str(val)
                    else:
                        # No existing Word table — create one
                        n_cols = len(headers)
                        tbl = doc.add_table(rows=1 + len(rows), cols=n_cols)
                        tbl.style = "Table Grid"
                        for ci, h in enumerate(headers):
                            cell = tbl.rows[0].cells[ci]
                            cell.text = str(h)
                            for run in cell.paragraphs[0].runs:
                                run.bold = True
                                run.font.size = Pt(9)
                        for ri, row_data in enumerate(rows):
                            for ci, val in enumerate(row_data):
                                if ci < n_cols:
                                    tbl.rows[ri + 1].cells[ci].text = str(val)
                                    for run in tbl.rows[ri + 1].cells[ci].paragraphs[0].runs:
                                        run.font.size = Pt(9)
                        paragraphs[start_para]._element.addnext(tbl._tbl)

                # Clear placeholder paragraphs
                for j in range(start_para, end_para + 1):
                    if j < len(paragraphs):
                        for run in paragraphs[j].runs:
                            run.text = ""

            elif replacement is not None:
                if replacement == "":
                    # Conditional excluded — clear all paragraphs in this block
                    for j in range(start_para, end_para + 1):
                        if j < len(paragraphs):
                            for run in paragraphs[j].runs:
                                run.text = ""
                else:
                    # Conditional included — just strip the outer {{ and }} markers
                    # Leave the inner paragraph text as-is (preserving formatting)
                    first_text = para_texts[start_para]
                    # Strip {{ from the opening paragraph
                    if "{{" in first_text:
                        stripped_first = first_text.replace("{{", "", 1)
                        if paragraphs[start_para].runs:
                            paragraphs[start_para].runs[0].text = stripped_first
                            for run in paragraphs[start_para].runs[1:]:
                                run.text = ""

                    # Strip }} from the closing paragraph
                    last_text = para_texts[end_para]
                    if "}}" in last_text:
                        # Remove the LAST occurrence of }}
                        idx = last_text.rfind("}}")
                        stripped_last = last_text[:idx] + last_text[idx + 2:]
                        if paragraphs[end_para].runs:
                            paragraphs[end_para].runs[0].text = stripped_last
                            for run in paragraphs[end_para].runs[1:]:
                                run.text = ""
                    # Everything in between stays as-is — no clearing
