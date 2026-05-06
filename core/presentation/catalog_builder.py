"""Build a slide catalog from a PPTX file — detection + LLM analysis + catalog save."""

import json
import os
import base64
import copy
import time
from pathlib import Path
from datetime import datetime

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import AzureChatOpenAI

from .template_detector import TemplateDetector, pptx_to_slide_images
from .slide_catalog import SlideCatalog, SlideType, ContentSlot, save_catalog


CATALOG_ANALYSIS_PROMPT = """You are a PowerPoint template analyst. You receive an IMAGE of a slide and its detected structure JSON.

Produce a CATALOG ENTRY for this slide that will be stored and reused for future presentation generation.

PRINCIPLES:
1. USE THE IMAGE to understand the visual layout, purpose, and spatial arrangement.
2. USE THE JSON for exact shape names and styling details.
3. Describe by CAPABILITY, not current content.
4. Write USE CASES — when should this slide type be selected?
5. Define CONTENT SLOTS — simplified list of what an LLM needs to fill.

COMPOUND LAYOUT DETECTION — look for these patterns:
- **Split layout**: left panel (bullets/icons) + right panel (table) side-by-side
- **Numbered cards**: repeated blocks of (colored rectangle + number badge + text)
- **Icon + text pairs**: small shape (checkmark, dot, icon) paired with a text box, repeated N times
- **Grouped elements**: GROUP shapes containing repeated sub-groups (e.g., 5 key activity items)

For compound patterns:
- Use accepts="repeatable_group" for the group shape
- Note the count of items and what each item contains in the description
- List each text element INSIDE the group as a separate content slot with its full path
  (e.g., shape_name="Group 24 > Group 1 > TextBox 23" for nested groups)

SLIDE TYPE CATEGORIES:
- title_cover: opening/cover slide
- section_header: section divider
- bullet_content: bullet points with optional icons
- numbered_content: numbered steps or cards
- split_layout: left panel + right panel (e.g., bullets left, table right)
- data_table: table-focused slide
- comparison: side-by-side comparison
- key_metrics: KPIs or metric cards
- process_flow: flowchart or process steps
- timeline: timeline or phased plan
- diagram: visual diagram (Venn, org chart, etc.)
- closing_cta: closing slide with call to action

Respond with valid JSON only:
{
  "slide_type": "<from categories above>",
  "display_name": "<short, clear name for the UI>",
  "purpose": "<1-2 sentences: what this slide is for>",
  "visual_description": "<describe what you SEE: layout regions, colors, compound patterns>",
  "use_cases": [
    "<scenario 1>", "<scenario 2>", "<scenario 3>"
  ],
  "best_for": "<one-liner: what content fits>",
  "not_suitable_for": "<one-liner: what doesn't fit>",
  "layout_regions": [
    {
      "region": "<left_panel | right_panel | header | body | footer | full_width>",
      "description": "<what this region contains visually>"
    }
  ],
  "content_slots": [
    {
      "slot_name": "<semantic name>",
      "shape_name": "<EXACT shape name from JSON — for nested groups use 'ParentGroup > ChildGroup > TextBox' path>",
      "accepts": "<short_text | paragraph | bullet_list | numbered_list | table | repeatable_group>",
      "max_length": "<approximate>",
      "description": "<what goes here>"
    }
  ],
  "fixed_elements": [
    {"shape_name": "<exact name>", "description": "<what this is>"}
  ],
  "layout_notes": "<observations about compound patterns, spatial arrangement>"
}"""


def _analyze_slide_for_catalog(llm: AzureChatOpenAI, slide_data: dict,
                               image_path: str, slide_num: int) -> dict:
    """Analyze one slide with image + JSON to produce catalog entry."""
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode()

    # Strip image blobs from JSON
    clean = copy.deepcopy(slide_data)
    for shape in clean.get("shapes", []):
        if "image" in shape:
            shape["image"].pop("blob_b64", None)
        for child in shape.get("children", []):
            if "image" in child:
                child["image"].pop("blob_b64", None)
    slide_json = json.dumps(clean, indent=2)

    for attempt in range(3):
        try:
            response = llm.invoke(
                [
                    SystemMessage(content=CATALOG_ANALYSIS_PROMPT),
                    HumanMessage(content=[
                        {"type": "text", "text": f"Analyze slide {slide_num}.\n\n{slide_json}"},
                        {"type": "image_url", "image_url": {
                            "url": f"data:image/png;base64,{img_b64}", "detail": "low"
                        }},
                    ]),
                    ],
                max_tokens=4096,
                temperature=0.1,
                timeout=120,
            )
            raw = response.content.strip()
            if raw.startswith("```"):
                raw = "\n".join(raw.split("\n")[1:-1])
            return json.loads(raw)
        except json.JSONDecodeError:
            if attempt < 2:
                time.sleep(3)
                continue
            return {"error": "JSON parse failed", "raw": raw[:500]}
        except Exception as e:
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
            else:
                return {"error": str(e)}


def build_catalog(llm: AzureChatOpenAI, pptx_path: str, output_dir: str,
                  template_name: str = None,
                  progress_callback=None,
                  soffice_path: str = None) -> SlideCatalog:
    """
    Full pipeline: PPTX -> detect -> render -> analyze per slide -> save catalog.

    Args:
        llm: LangChain AzureChatOpenAI instance (smart model)
        pptx_path: path to the template PPTX
        output_dir: base output directory (catalogs will be under output_dir/catalogs/<name>/)
        template_name: optional display name (defaults to filename stem)
        progress_callback: optional fn(message, progress_fraction)
        soffice_path: optional explicit path to the soffice binary
    """
    pptx_path = str(Path(pptx_path).resolve())
    if not template_name:
        template_name = Path(pptx_path).stem

    dir_name = template_name.replace(" ", "_").replace("/", "_")[:60]
    cat_dir = os.path.join(output_dir, "catalogs", dir_name)
    thumb_dir = os.path.join(cat_dir, "thumbnails")
    os.makedirs(thumb_dir, exist_ok=True)

    if progress_callback:
        progress_callback("Detecting template structure...", 0.05)

    # 1. Detect
    detector = TemplateDetector()
    schema = detector.detect(pptx_path)

    if progress_callback:
        progress_callback("Rendering slide images...", 0.15)

    # 2. Render thumbnails (150 DPI for good sidebar viewing, not too heavy)
    image_paths = pptx_to_slide_images(pptx_path, thumb_dir, dpi=150,
                                       soffice_path=soffice_path)

    # 3. Analyze each slide
    slide_types = []
    total = len(schema["slides"])
    analysis_start = time.time()
    MAX_CATALOG_TIME = 900  # 15 minutes max for entire catalog

    for idx, (slide_data, img_path) in enumerate(zip(schema["slides"], image_paths)):
        # Overall timeout — save what we have so far
        if time.time() - analysis_start > MAX_CATALOG_TIME:
            if progress_callback:
                progress_callback(f"Timeout after {idx}/{total} slides. Saving partial catalog.", 0.9)
            break

        slide_num = idx + 1
        if progress_callback:
            progress_callback(
                f"Analyzing slide {slide_num}/{total}...",
                0.2 + 0.7 * (idx / total)
            )

        result = _analyze_slide_for_catalog(llm, slide_data, img_path, slide_num)

        if "error" in result:
            continue

        # Build SlideType
        slots = [
            ContentSlot(
                slot_name=s.get("slot_name", ""),
                shape_name=s.get("shape_name", ""),
                accepts=s.get("accepts", "short_text"),
                max_length=s.get("max_length", ""),
                description=s.get("description", ""),
            )
            for s in result.get("content_slots", [])
        ]

        slide_type = result.get("slide_type", "unknown")
        display_name = result.get("display_name", slide_type.replace("_", " ").title())
        slide_types.append(SlideType(
            slide_id=f"{slide_type}_{idx:02d}",
            slide_index=idx,
            slide_type=slide_type,
            display_name=display_name,
            purpose=result.get("purpose", ""),
            visual_description=result.get("visual_description", ""),
            use_cases=result.get("use_cases", []),
            best_for=result.get("best_for", ""),
            not_suitable_for=result.get("not_suitable_for", ""),
            content_slots=slots,
            thumbnail_path=str(img_path),
            fixed_elements=result.get("fixed_elements", []),
            layout_notes=result.get("layout_notes", ""),
        ))

    # 4. Save catalog
    catalog = SlideCatalog(
        template_name=template_name,
        source_pptx=pptx_path,
        total_slides=total,
        slide_types=slide_types,
        catalog_dir=cat_dir,
        analyzed_at=datetime.now().isoformat(),
    )
    save_catalog(catalog, cat_dir)

    # Save source PPTX path
    with open(os.path.join(cat_dir, "source_pptx_path.txt"), "w") as f:
        f.write(pptx_path)

    if progress_callback:
        progress_callback("Catalog saved!", 1.0)

    return catalog
