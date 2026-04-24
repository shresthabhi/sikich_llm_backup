"""Template analyzer for detecting {{...}} placeholders in DOCX files and
generating a structured variable schema via LLM interpretation.

Uses brace-counting (not regex) to correctly handle nested placeholders
like ``{{optional section containing {{SOWEndDate}} text}}``.
"""

import re
import json
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple

from docx import Document
from lxml import etree
from langchain_openai import AzureChatOpenAI

from core.utils.logger import setup_logger

logger = setup_logger("template_analyzer")


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class RawPlaceholder:
    """A placeholder block detected by brace-counting."""
    raw_text: str           # text between the outermost {{ }}
    location_type: str      # "paragraph", "textbox", "table", "header", "footer"
    location_index: int     # paragraph index (start para for multi-line)
    end_index: Optional[int] = None       # end paragraph index (if multi-line)
    is_multiline: bool = False
    nested_placeholders: List[str] = field(default_factory=list)
    table_coords: Optional[Dict] = None
    context_before: str = ""
    context_after: str = ""

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class DetectedVariable:
    """A variable produced by LLM interpretation of raw placeholders."""
    variable_id: str
    display_name: str
    type: str  # string | number | date | currency | choice | text | conditional | table
    description: str
    prompt: str
    required: bool = True
    options: Optional[List[str]] = None
    default_value: Optional[str] = None
    format_hint: Optional[str] = None
    raw_placeholders: List[str] = field(default_factory=list)
    context_snippet: Optional[str] = None
    contained_variables: Optional[List[str]] = None  # for conditionals: nested var ids
    table_columns: Optional[List[str]] = None         # for tables: column names

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class AnalysisResult:
    """Full result of template analysis."""
    variables: List[DetectedVariable]
    placeholder_map: Dict[str, List[str]]
    raw_placeholders: List[RawPlaceholder]

    def to_dict(self) -> Dict:
        return {
            "variables": [v.to_dict() for v in self.variables],
            "placeholder_map": self.placeholder_map,
            "raw_placeholders": [p.to_dict() for p in self.raw_placeholders],
        }


PLACEHOLDER_PATTERN = re.compile(r"\{\{([^}]+)\}\}")


# ---------------------------------------------------------------------------
# Brace-counting extractor
# ---------------------------------------------------------------------------

def extract_brace_blocks(text: str) -> List[Tuple[int, int, str]]:
    """Find all top-level ``{{ ... }}`` blocks using brace counting.

    Returns list of (start_pos, end_pos, inner_text) for each outermost block.
    Correctly handles nested ``{{ }}`` inside outer blocks.
    """
    blocks: List[Tuple[int, int, str]] = []
    i = 0
    length = len(text)

    while i < length - 1:
        if text[i] == "{" and text[i + 1] == "{":
            # Found opening {{ — count depth
            depth = 1
            start = i
            i += 2
            while i < length - 1 and depth > 0:
                if text[i] == "{" and text[i + 1] == "{":
                    depth += 1
                    i += 2
                elif text[i] == "}" and text[i + 1] == "}":
                    depth -= 1
                    if depth == 0:
                        end = i + 2
                        inner = text[start + 2 : end - 2]
                        blocks.append((start, end, inner))
                        i = end
                        break
                    i += 2
                else:
                    i += 1
            else:
                # Unclosed {{ — skip
                i = start + 2
        else:
            i += 1

    return blocks


def find_nested_vars(inner_text: str) -> List[str]:
    """Find nested ``{{var}}`` names within a block's inner text."""
    nested = []
    for _, _, sub_inner in extract_brace_blocks(inner_text):
        # Only count as nested if it's a simple variable (no further nesting)
        if "{{" not in sub_inner:
            nested.append(sub_inner.strip())
    return nested


class TemplateAnalyzer:
    """Scans DOCX files for {{...}} placeholders and uses an LLM to interpret
    them into a structured variable schema."""

    def __init__(self, llm: AzureChatOpenAI):
        self.llm = llm
        self.logger = logger

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def analyze(self, file_path: str) -> AnalysisResult:
        self.logger.info(f"Analyzing template: {file_path}")
        doc = Document(file_path)

        raw_placeholders = self._scan_document(doc)
        self.logger.info(f"Detected {len(raw_placeholders)} raw placeholder(s)")

        if not raw_placeholders:
            return AnalysisResult(variables=[], placeholder_map={}, raw_placeholders=[])

        variables, placeholder_map = self._interpret_with_llm(raw_placeholders)
        self.logger.info(f"LLM produced {len(variables)} variable(s)")

        # Create fallback variables for any raw_placeholders the LLM didn't map
        self._fill_orphan_placeholders(variables, placeholder_map, raw_placeholders)

        self._enrich_context_snippets(variables, raw_placeholders)
        variables = self._order_by_appearance(variables, raw_placeholders)

        return AnalysisResult(
            variables=variables,
            placeholder_map=placeholder_map,
            raw_placeholders=raw_placeholders,
        )

    def analyze_bytes(self, file_bytes: bytes) -> AnalysisResult:
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name
        try:
            return self.analyze(tmp_path)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    # ------------------------------------------------------------------
    # Scanning
    # ------------------------------------------------------------------

    def _scan_document(self, doc: Document) -> List[RawPlaceholder]:
        placeholders: List[RawPlaceholder] = []

        # 1. Text boxes (cover page)
        placeholders.extend(self._scan_textboxes(doc))

        # 2. Body paragraphs — unified brace-counting across all paragraphs
        placeholders.extend(self._scan_paragraphs(doc.paragraphs, "paragraph"))

        # 3. Tables
        for ti, table in enumerate(doc.tables):
            for ri, row in enumerate(table.rows):
                for ci, cell in enumerate(row.cells):
                    cell_text = cell.text
                    if "{{" in cell_text:
                        for block in extract_brace_blocks(cell_text):
                            _, _, inner = block
                            ctx_before = cell_text[:block[0]][-80:].strip()
                            ctx_after = cell_text[block[1]:][:80].strip()
                            placeholders.append(RawPlaceholder(
                                raw_text=inner.strip(),
                                location_type="table",
                                location_index=ti,
                                table_coords={"table": ti, "row": ri, "col": ci},
                                context_before=ctx_before,
                                context_after=ctx_after,
                                nested_placeholders=find_nested_vars(inner),
                            ))

        # 4. Headers / footers
        for si, section in enumerate(doc.sections):
            if section.header:
                placeholders.extend(
                    self._scan_paragraphs(section.header.paragraphs, "header", base_index=si)
                )
            if section.footer:
                placeholders.extend(
                    self._scan_paragraphs(section.footer.paragraphs, "footer", base_index=si)
                )

        return placeholders

    def _scan_paragraphs(
        self,
        paragraphs,
        location_type: str,
        base_index: int = 0,
    ) -> List[RawPlaceholder]:
        """Scan a sequence of paragraphs using brace-counting.

        Handles both single-paragraph and multi-paragraph ``{{ }}`` blocks.
        """
        results: List[RawPlaceholder] = []

        # Build a combined text with paragraph separators
        PARA_SEP = "\n<<PARA>>\n"
        para_texts = [p.text for p in paragraphs]
        combined = PARA_SEP.join(para_texts)

        if "{{" not in combined:
            return results

        # Find all top-level blocks in the combined text
        blocks = extract_brace_blocks(combined)

        for start_pos, end_pos, inner in blocks:
            # Determine which paragraph(s) this block spans
            text_before_start = combined[:start_pos]
            text_before_end = combined[:end_pos]
            start_para = text_before_start.count("<<PARA>>")
            end_para = text_before_end.count("<<PARA>>")

            is_multiline = start_para != end_para
            nested = find_nested_vars(inner)

            # Context
            ctx_before = combined[max(0, start_pos - 80):start_pos].replace("<<PARA>>", " ").strip()
            ctx_after = combined[end_pos:end_pos + 80].replace("<<PARA>>", " ").strip()

            # Clean the PARA_SEP markers from inner text
            clean_inner = inner.replace("<<PARA>>", " ").strip()
            # Collapse multiple spaces
            clean_inner = " ".join(clean_inner.split())

            results.append(RawPlaceholder(
                raw_text=clean_inner,
                location_type=location_type,
                location_index=start_para + base_index,
                end_index=end_para + base_index if is_multiline else None,
                is_multiline=is_multiline,
                nested_placeholders=nested,
                context_before=ctx_before,
                context_after=ctx_after,
            ))

        return results

    def _scan_textboxes(self, doc: Document) -> List[RawPlaceholder]:
        ns = {
            "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
            "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
        }
        results: List[RawPlaceholder] = []

        xml_roots = [doc.element.body]
        for section in doc.sections:
            xml_roots.append(section.header._element)
            xml_roots.append(section.footer._element)

        for root in xml_roots:
            for idx, txbx in enumerate(root.findall(".//wps:txbx", ns)):
                text_nodes = txbx.findall(".//w:t", ns)
                full_text = "".join(t.text or "" for t in text_nodes)
                if not full_text.strip() or "{{" not in full_text:
                    continue
                for block in extract_brace_blocks(full_text):
                    _, _, inner = block
                    ctx_before = full_text[:block[0]][-80:].strip()
                    ctx_after = full_text[block[1]:][:80].strip()
                    results.append(RawPlaceholder(
                        raw_text=inner.strip(),
                        location_type="textbox",
                        location_index=idx,
                        context_before=ctx_before,
                        context_after=ctx_after,
                        nested_placeholders=find_nested_vars(inner),
                    ))

        return results

    # ------------------------------------------------------------------
    # Post-processing
    # ------------------------------------------------------------------

    @staticmethod
    def _fill_orphan_placeholders(
        variables: List[DetectedVariable],
        placeholder_map: Dict[str, List[str]],
        raw_placeholders: List[RawPlaceholder],
    ) -> None:
        """Create fallback variables for raw_placeholders the LLM didn't map.

        Skips nested placeholders that appear inside conditional blocks
        (those are already covered by the conditional's contained_variables).
        """
        # Collect all claimed raw texts (including nested inside conditionals)
        claimed: set = set()
        for var in variables:
            for raw in var.raw_placeholders:
                claimed.add(raw)
            # Nested vars inside conditionals are claimed too
            if var.contained_variables:
                for n in var.contained_variables:
                    claimed.add(n)

        # Also collect nested_placeholders from raw_placeholders themselves
        nested_set: set = set()
        for rp in raw_placeholders:
            for n in rp.nested_placeholders:
                nested_set.add(n)

        for rp in raw_placeholders:
            raw = rp.raw_text
            if raw in claimed or raw in nested_set:
                continue
            # Skip very long blocks (likely conditionals/tables the LLM already handled)
            if len(raw) > 100 or rp.is_multiline:
                continue

            var_id = re.sub(r"[^a-zA-Z0-9]+", "_", raw).strip("_").lower()[:30]
            if not var_id:
                var_id = f"var_{len(variables)}"

            # Avoid duplicate IDs
            existing_ids = {v.variable_id for v in variables}
            if var_id in existing_ids:
                var_id = f"{var_id}_{len(variables)}"

            var = DetectedVariable(
                variable_id=var_id,
                display_name=raw[:50],
                type="string",
                description=f"Value for: {raw}",
                prompt=f"What value should replace '{raw}'?",
                required=True,
                raw_placeholders=[raw],
            )
            variables.append(var)
            placeholder_map[var_id] = [raw]
            claimed.add(raw)

    @staticmethod
    def _enrich_context_snippets(
        variables: List[DetectedVariable],
        raw_placeholders: List[RawPlaceholder],
    ) -> None:
        by_raw: Dict[str, RawPlaceholder] = {}
        for rp in raw_placeholders:
            by_raw[rp.raw_text] = rp

        for var in variables:
            snippets = []
            for raw in var.raw_placeholders:
                rp = by_raw.get(raw)
                if rp:
                    parts = [p for p in [rp.context_before, rp.raw_text[:120], rp.context_after] if p]
                    snippets.append(" ".join(parts))
            if snippets:
                var.context_snippet = snippets[0]

    @staticmethod
    def _order_by_appearance(
        variables: List[DetectedVariable],
        raw_placeholders: List[RawPlaceholder],
    ) -> List[DetectedVariable]:
        raw_order: Dict[str, int] = {}
        for idx, rp in enumerate(raw_placeholders):
            if rp.raw_text not in raw_order:
                raw_order[rp.raw_text] = idx

        def _key(v: DetectedVariable) -> int:
            positions = [raw_order.get(r, 9999) for r in v.raw_placeholders]
            return min(positions) if positions else 9999

        return sorted(variables, key=_key)

    # ------------------------------------------------------------------
    # LLM interpretation
    # ------------------------------------------------------------------

    def _interpret_with_llm(
        self, raw_placeholders: List[RawPlaceholder]
    ) -> tuple[List[DetectedVariable], Dict[str, List[str]]]:

        ph_descriptions = []
        for i, ph in enumerate(raw_placeholders, 1):
            ctx = f'Before: "{ph.context_before}" | After: "{ph.context_after}"'
            nested_info = ""
            if ph.nested_placeholders:
                nested_info = f"\n   Nested variables inside: {ph.nested_placeholders}"
            multiline_info = ""
            if ph.is_multiline:
                multiline_info = f"\n   Spans multiple paragraphs (para {ph.location_index} to {ph.end_index})"

            ph_descriptions.append(
                f"{i}. Placeholder text: \"{ph.raw_text[:300]}\"\n"
                f"   Location: {ph.location_type} (index {ph.location_index})\n"
                f"   Surrounding context: {ctx}"
                f"{nested_info}{multiline_info}"
            )

        placeholders_block = "\n".join(ph_descriptions)

        prompt = f"""You are a document template analyzer. Below is a list of placeholders found inside a DOCX template. Each placeholder was wrapped in double curly braces ({{{{ }}}}) by the business team.

Your job: produce a JSON array of variable definitions. For each **unique logical variable**, output one object with these fields:

- "variable_id": a short snake_case identifier (e.g. "company_name")
- "display_name": a human-friendly label (e.g. "Company Name")
- "type": one of "string", "number", "date", "currency", "choice", "text", "conditional", "table"
  - Use "conditional" for drafter notes, optional paragraphs, or choose-between sections where the user decides whether to include/exclude a section or choose between paragraph options. These are often multi-paragraph blocks containing instructions like "remove if not applicable", "either...or", "Drafter Note".
  - Use "table" when the placeholder describes a table structure (mentions "table", "columns", "headers", "rows").
  - Use "choice" when the placeholder shows a small set of options (e.g. "month/quarter").
  - Use "currency" for monetary amounts.
  - Use "date" for dates.
  - Use "text" for long free-form content.
  - Use "string" for short values.
  - Use "number" for numeric values that are not currency.
- "description": a short description of what the user should provide. For "conditional" type, explain what section will be included/excluded and what the options are.
- "prompt": the question to ask the user (natural language)
- "required": true or false
- "options": (for "choice" type) a JSON array of option strings. For "conditional" type with multiple paragraph choices, list the choice descriptions.
- "default_value": a sensible default if one can be inferred, else null
- "format_hint": (for currency/number/date) a format example, else null
- "raw_placeholders": a JSON array of the exact raw placeholder texts (inside the {{}}) that this variable covers. Include ALL occurrences.
- "contained_variables": (only for "conditional" type) a JSON array of variable_id strings for any nested {{...}} placeholders found inside this block. These are separate variables that also need values.
- "table_columns": (only for "table" type) a JSON array of column name strings extracted from the description.

IMPORTANT RULES:
1. If the same logical variable appears multiple times, produce ONE variable entry with all raw texts listed.
2. Multi-paragraph blocks with instructions, drafter notes, or "either...or" patterns → type "conditional".
3. Blocks that describe table structure → type "table".
4. Nested variables inside conditional blocks should ALSO appear as separate variable entries (they are independent fill-in values).
5. Infer types from context: dollar amounts → currency, dates → date, numbers → number.
6. Mark drafter notes, conditional sections, and truly optional fields as required=false.

Return ONLY the JSON array, no markdown fences, no explanation.

PLACEHOLDERS:
{placeholders_block}"""

        try:
            response = self.llm.invoke(prompt)
            content = response.content.strip()

            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*", "", content)
                content = re.sub(r"\s*```$", "", content)

            parsed = json.loads(content)
            if not isinstance(parsed, list):
                raise ValueError("LLM response is not a JSON array")

            variables: List[DetectedVariable] = []
            placeholder_map: Dict[str, List[str]] = {}

            for item in parsed:
                var = DetectedVariable(
                    variable_id=item["variable_id"],
                    display_name=item["display_name"],
                    type=item["type"],
                    description=item["description"],
                    prompt=item["prompt"],
                    required=item.get("required", True),
                    options=item.get("options"),
                    default_value=item.get("default_value"),
                    format_hint=item.get("format_hint"),
                    raw_placeholders=item.get("raw_placeholders", []),
                    contained_variables=item.get("contained_variables"),
                    table_columns=item.get("table_columns"),
                )
                variables.append(var)
                placeholder_map[var.variable_id] = var.raw_placeholders

            return variables, placeholder_map

        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse LLM response as JSON: {e}")
            return self._fallback_variables(raw_placeholders)
        except Exception as e:
            self.logger.error(f"LLM interpretation failed: {e}", exc_info=True)
            return self._fallback_variables(raw_placeholders)

    def _fallback_variables(
        self, raw_placeholders: List[RawPlaceholder]
    ) -> tuple[List[DetectedVariable], Dict[str, List[str]]]:
        self.logger.warning("Using fallback variable generation (no LLM)")
        seen: Dict[str, DetectedVariable] = {}
        placeholder_map: Dict[str, List[str]] = {}

        for ph in raw_placeholders:
            raw = ph.raw_text.strip()
            var_id = re.sub(r"[^a-zA-Z0-9]+", "_", raw).strip("_").lower()[:40]
            if not var_id:
                var_id = f"placeholder_{len(seen)}"

            if var_id in seen:
                if raw not in placeholder_map[var_id]:
                    placeholder_map[var_id].append(raw)
                continue

            var = DetectedVariable(
                variable_id=var_id,
                display_name=raw[:60],
                type="string",
                description=raw,
                prompt=f"Please provide a value for: {raw}",
                required=True,
                raw_placeholders=[raw],
            )
            seen[var_id] = var
            placeholder_map[var_id] = [raw]

        return list(seen.values()), placeholder_map
