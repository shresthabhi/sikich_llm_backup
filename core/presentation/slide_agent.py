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
- Include ALL data — every bullet, every table row, every cost figure. You may rephrase for slide readability but NEVER drop content.
- Never invent content not in the user's data.
- A slide type CAN be reused for multiple sections.
- If the catalog has a closing/thank-you/diagram slide type and the user's content doesn't end with one, ADD a closing slide at the end.
- Use shape_name (not slot_name) in modifications.
- Use **bold** for key terms.
- Target EVERY content shape on each slide. Any shape you don't target will be cleared.

CONTENT COMPLETENESS (critical):
- For bullet_list content: include ALL bullet points from the source. If a section has 12 bullets, the items array must have 12 entries. Count them.
- For tables: use set_table_data with the EXACT table shape name (e.g., "Table 3", "Table 34"). Include ALL columns from the source data. If the input has 4 columns, output 4 columns. Include ALL rows. Include headers as the first row.
- If a table slot in the catalog says "Column 1", "Column 2" etc., IGNORE those sub-slots. Instead use set_table_data on the parent table shape name with the full rows array.
- Do NOT add bullet characters ("•", "-") inside table cells. Just the text.
- When a slide has multiple text sections (e.g., 3 headers with bullets under each), combine ALL of them into the main content text box using set_bullet_list with all items.

Actions:
- replace_text: {"action": "replace_text", "shape_name": "<shape_name>", "new_text": "..."}
- set_bullet_list: {"action": "set_bullet_list", "shape_name": "<shape_name>", "items": ["...", "..."]}
- set_numbered_list: {"action": "set_numbered_list", "shape_name": "<shape_name>", "items": ["...", "..."]}
- set_table_data: {"action": "set_table_data", "shape_name": "<shape_name>", "rows": [["H1","H2"],["D1","D2"]]}
- set_group_items: {"action": "set_group_items", "shape_name": "<group name>", "items": ["...", "..."]}
- replace_nested_text: {"action": "replace_nested_text", "shape_path": "Group > Child > TextBox", "new_text": "..."}
- draw_timeline: Use when data has phases/milestones across time periods. {"action": "draw_timeline", "shape_name": "any", "title": "Project Timeline", "columns": ["Week 1-2","Week 3-8","Week 9-12","Week 13-14","Week 15-16"], "items": [{"label": "Phase", "sublabel": "short desc", "column": "Week 9-12", "color_index": 0}]}
  For each item, prefer ONE of these ways to place it on the columns (pick the most accurate for the data):
    a) "column": exact column label this phase occupies (single column)
    b) "columns": list of exact column labels when a phase spans multiple columns, e.g. ["Week 13-14","Week 15-16"]
    c) "start_week"+"end_week": raw numeric week range (integers) — use when columns represent weeks; the engine maps them to the right column(s)
    d) "start"+"end": 0-based column indices (only when you can count indices reliably; prefer (a)/(b)/(c))
  Rule: never duplicate a column range across two phases. Every phase must map to at least one column.
- draw_process_flow: Use when data has sequential steps/phases. {"action": "draw_process_flow", "shape_name": "any", "title": "Implementation Process", "steps": [{"number": "01", "title": "Plan", "description": "Define scope"}]}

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


# ===================================================================
# MODIFICATION INTERPRETER: current deck state + user request → updated state
# ===================================================================

MODIFY_SYSTEM = """You are a presentation editor. You receive:
1. CATALOG: available slide types from the template
2. CURRENT DECK: the lineup of slides with their current modifications
3. USER MESSAGE: a question, feedback, or edit request
4. ACTIVE SLIDE: which slide the user is looking at (if any)

OPERATION TYPES:
- question: The user is asking a question, giving feedback, or seeking clarification. Respond conversationally. Do NOT modify the deck.
- preview: The user wants to modify slides. Return a PLAN describing what you'll change. The actual modifications are included but will NOT be applied until the user confirms.
- apply_confirmed: The user is confirming a previous preview ("yes", "apply", "do it", "go ahead", "looks good"). Return apply_steps field.

WHEN TO USE EACH OPERATION:
- question: For questions ("?"), feedback without clear action, ambiguous/vague requests ("make it better"). Ask for specifics.
- preview: For ANY clear modification request (add, change, remove, delete, replace, reword, combine, split, move, swap). ALWAYS preview first — never modify directly.
- apply_confirmed: ONLY when the user's message is confirming a previous preview they saw in chat history.

HUMAN-READABLE REFERENCES (critical):
- NEVER mention shape names (TextBox 3, Group 24, Table 34) to the user in description or steps.
- Always reference by CONTENT: "the bullet list starting with 'Filevine is...'"
- Always reference by PURPOSE: "the cost table on slide 5", "the title that says 'Overview'"
- Always reference by POSITION: "slide 3", "the last slide"

MULTI-COMMAND DECOMPOSITION:
- If the user sends multiple changes in one message, break them into numbered STEPS.
- Each step = one atomic change (one slide affected, one operation).
- Steps are ordered logically (structural changes like delete/add LAST to avoid position drift).

TARGETED MODIFICATION RULES:
- ONLY include slide_contents for affected positions. The system preserves all other slides automatically.
- affected_positions should ONLY list positions where modifications actually changed.
- "Slide 3" means position index 2 (0-based).

ACTIONS (for slide_contents modifications):
- replace_text, set_bullet_list, set_numbered_list, set_table_data
- set_group_items, replace_nested_text, remove_shape
- draw_timeline, draw_process_flow
- Use shape_name (not slot_name). pos_key must be sequential: "0", "1", "2".

RESPONSE FORMAT:

For preview:
{
  "operation": "preview",
  "description": "Here's what I'll change:",
  "steps": [
    {
      "step_index": 0,
      "label": "Merge slides 2 and 3",
      "detail": "Slide 2 will become:\\n  Title: Overview & Implementation\\n  • Combined bullet points from both slides\\n  [Slide 3 will be removed]",
      "operation_type": "content_edit",
      "affected_positions": [1, 2]
    }
  ],
  "affected_positions": [1, 2],
  "lineup": [<full lineup>],
  "slide_contents": {<ONLY affected slides>}
}

For apply_confirmed:
{
  "operation": "apply_confirmed",
  "apply_steps": "all",
  "description": "Applying changes...",
  "affected_positions": [],
  "lineup": [],
  "slide_contents": {}
}

For question:
{
  "operation": "question",
  "description": "<conversational response>",
  "affected_positions": [],
  "lineup": [],
  "slide_contents": {}
}"""


def interpret_modification(
    llm: AzureChatOpenAI, catalog: SlideCatalog, deck_state: dict,
    user_message: str, active_slide_index: int | None = None,
    chat_history: list[dict] | None = None
) -> dict:
    """Interpret a user's edit request and return updated deck state."""
    from langchain_core.messages import AIMessage

    catalog_summary = catalog.summary()
    lineup = deck_state.get("lineup", [])
    slide_contents = deck_state.get("slide_contents", {})

    # Build current deck description for LLM
    # Full modifications only for the active slide; summaries for the rest (keeps payload small)
    current_deck = []
    for entry in lineup:
        pos = entry.get("pos_key", str(lineup.index(entry)))
        mods = slide_contents.get(pos, {}).get("modifications", [])
        deck_entry = {
            "position": int(pos),
            "slide_id": entry["slide_id"],
            "slide_index": entry["slide_index"],
            "display_name": entry.get("content_preview", ""),
        }
        # Full detail for active slide so LLM can make precise edits
        if active_slide_index is not None and int(pos) == active_slide_index:
            deck_entry["modifications"] = mods
        else:
            # Compact summary — enough for context, not enough to bloat the prompt
            mod_summary = []
            for m in mods:
                s = {"action": m.get("action", ""), "shape_name": m.get("shape_name", "")}
                if m.get("action") == "replace_text":
                    s["text_preview"] = m.get("new_text", "")[:80]
                elif m.get("action") in ("set_bullet_list", "set_numbered_list"):
                    s["item_count"] = len(m.get("items", []))
                elif m.get("action") == "set_table_data":
                    rows = m.get("rows", [])
                    s["rows"] = len(rows)
                    s["cols"] = len(rows[0]) if rows else 0
                    if rows:
                        s["headers"] = rows[0]
                mod_summary.append(s)
            deck_entry["modifications_summary"] = mod_summary
        current_deck.append(deck_entry)

    active_ctx = ""
    if active_slide_index is not None:
        active_ctx = f"\nACTIVE SLIDE: Position {active_slide_index} (slide {active_slide_index + 1} in the deck). If the user says 'this slide', 'the title', etc. without specifying a number, they mean this one."

    # Include working content if the request seems to reference it
    content_ctx = ""
    working = deck_state.get("working_content", "")
    if working and any(kw in user_message.lower() for kw in [
        "missed", "missing", "original", "add section", "add a section",
        "from my input", "from the content", "include", "you forgot",
        "from my data", "source content", "input data",
    ]):
        content_ctx = f"\n\nORIGINAL USER CONTENT (reference — use this to find missing data):\n{working[:3000]}"

    user_msg = f"""SLIDE CATALOG:
{catalog_summary}

CURRENT DECK ({len(lineup)} slides):
{json.dumps(current_deck, indent=2)}
{active_ctx}{content_ctx}

USER MESSAGE: {user_message}"""

    # Build multi-message sequence with conversation history
    messages = [SystemMessage(content=MODIFY_SYSTEM)]

    if chat_history:
        for msg in chat_history[-10:]:
            role = msg.get("role", "")
            content = msg.get("content", "")
            if not content:
                continue
            if role == "user":
                messages.append(HumanMessage(content=content))
            elif role == "assistant":
                messages.append(AIMessage(content=content))

    messages.append(HumanMessage(content=user_msg))

    # Call LLM with retry
    for attempt in range(3):
        try:
            response = llm.invoke(messages, max_tokens=16000, temperature=0.2)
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
