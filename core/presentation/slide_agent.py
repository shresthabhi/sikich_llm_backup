"""Slide agent — categorizes data, selects slides, generates content."""

import json
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import AzureChatOpenAI

from .slide_catalog import SlideCatalog, SlideType


def _llm_call(llm: AzureChatOpenAI, system: str, user: str, max_tokens: int = 4096) -> dict:
    """Make an LLM call with retry logic. Returns parsed JSON."""
    for attempt in range(3):
        try:
            response = llm.invoke(
                [SystemMessage(content=system), HumanMessage(content=user)],
                max_tokens=max_tokens,
                temperature=0.2,
            )
            raw = response.content.strip()
            if raw.startswith("```"):
                raw = "\n".join(raw.split("\n")[1:-1])
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"error": "JSON parse failed", "raw": raw[:500]}
        except Exception as e:
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
            else:
                return {"error": str(e)}


# ===================================================================
# SINGLE-CALL PIPELINE: data + catalog -> slide lineup with content
# ===================================================================

DIRECT_SYSTEM = """You are a presentation builder. Map each section of the user's data to a slide type from the catalog, then fill content_slots.

Rules:
- Count the user's section headers first (e.g., "Slide 1:", "## Slide 2"). Output EXACTLY that many slides.
- One slide per section. NEVER merge or skip sections.
- Include ALL data (bullets, tables, costs). You may rephrase for slide readability.
- Never invent content not in the user's data.
- A slide type CAN be reused for multiple sections.
- Use shape_name (not slot_name) in modifications.
- Use **bold** for key terms.
- For tables: use set_table_data with ALL rows including headers. Include exact values.
- Do NOT add bullet characters inside table cells.

Actions:
- replace_text: {"action": "replace_text", "shape_name": "<shape_name>", "new_text": "..."}
- set_bullet_list: {"action": "set_bullet_list", "shape_name": "<shape_name>", "items": ["...", "..."]}
- set_numbered_list: {"action": "set_numbered_list", "shape_name": "<shape_name>", "items": ["...", "..."]}
- set_table_data: {"action": "set_table_data", "shape_name": "<shape_name>", "rows": [["H1","H2"],["D1","D2"]]}
- set_group_items: {"action": "set_group_items", "shape_name": "<group name>", "items": ["...", "..."]}
- replace_nested_text: {"action": "replace_nested_text", "shape_path": "Group > Child > TextBox", "new_text": "..."}

Respond with valid JSON only:
{
  "slides": [
    {
      "slide_id": "<slide_id from catalog>",
      "slide_index": "<slide_index from catalog>",
      "reason": "<why this slide type>",
      "content_preview": "<1-line summary>",
      "modifications": [
        {"action": "replace_text", "shape_name": "TextBox 4", "new_text": "..."},
        {"action": "set_table_data", "shape_name": "Table 5", "rows": [["H1","H2"],["D1","D2"]]}
      ]
    }
  ]
}"""


def propose_and_generate(llm: AzureChatOpenAI, catalog: SlideCatalog, raw_text: str,
                         target_slides: int = 10,
                         progress_callback=None) -> dict:
    """
    Single LLM call: raw text + catalog -> slide lineup with content.
    No intermediate categorization — the LLM decides the best presentation directly.
    """
    if progress_callback:
        progress_callback("Analyzing data and selecting slides...", 0.2)

    catalog_summary = catalog.summary()

    user_msg = f"""SLIDE CATALOG:
{catalog_summary}

USER'S DATA:
{raw_text}

Create a presentation using {target_slides} slides (or as many as the content needs). Select the best slide types and fill their content_slots with the user's data. Present ALL the data — don't skip or summarize anything."""

    result = _llm_call(llm, DIRECT_SYSTEM, user_msg, max_tokens=16000)

    if "error" in result:
        if progress_callback:
            progress_callback("Error!", 1.0)
        return result

    # Extract lineup and contents — keyed by POSITION (not slide_id) to handle duplicates
    slides = result.get("slides", [])
    lineup = []
    slide_contents = {}  # key = position index (str), not slide_id
    selected_indices = []

    for i, entry in enumerate(slides):
        slide_id = entry.get("slide_id", "")
        pos_key = str(i)  # unique key per lineup position
        lineup.append({
            "slide_id": slide_id,
            "slide_index": entry.get("slide_index", 0),
            "reason": entry.get("reason", ""),
            "content_preview": entry.get("content_preview", ""),
            "pos_key": pos_key,
        })
        slide_contents[pos_key] = {
            "modifications": entry.get("modifications", [])
        }
        selected_indices.append(entry.get("slide_index", 0))

    if progress_callback:
        progress_callback(f"Selected {len(slides)} slides!", 1.0)

    return {
        "categories": [],
        "lineup": lineup,
        "slide_contents": slide_contents,
        "selected_indices": selected_indices,
    }


# Keep fill_slide_content for the "add slide" feature in the UI
def fill_slide_content(llm: AzureChatOpenAI, slide_type: SlideType, data_category: dict) -> dict:
    """Generate modification spec for one slide (used when user manually adds a slide)."""
    slide_desc = {
        "slide_type": slide_type.slide_type,
        "purpose": slide_type.purpose,
        "content_slots": [
            {"slot_name": s.slot_name, "shape_name": s.shape_name,
             "accepts": s.accepts, "max_length": s.max_length}
            for s in slide_type.content_slots
        ],
    }

    return _llm_call(
        llm,
        """Generate content for this slide's content_slots based on the data provided.
Return JSON: {"modifications": [{"action": "replace_text", "shape_name": "...", "new_text": "..."}, ...]}""",
        f"SLIDE TYPE:\n{json.dumps(slide_desc, indent=2)}\n\nDATA:\n{json.dumps(data_category, indent=2)}",
    )
