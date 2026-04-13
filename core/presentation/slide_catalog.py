"""Slide catalog — data model for slide types with use cases and content slots."""

import json
import os
import shutil
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


@dataclass
class ContentSlot:
    """A fillable slot on a slide (title, bullet list, table, etc.)."""
    slot_name: str          # e.g. "title", "bullets", "table_data"
    shape_name: str         # exact shape name in the PPTX (for the engine)
    accepts: str            # "short_text", "paragraph", "bullet_list", "numbered_list", "table"
    max_length: str = ""    # e.g. "~50 chars", "5-8 items"
    description: str = ""   # what goes here


@dataclass
class SlideType:
    """A reusable slide type from a template."""
    slide_id: str                   # unique ID: e.g. "title_cover_00"
    slide_index: int                # index in the original PPTX
    slide_type: str                 # category: title_cover, bullet_content, data_table, etc.
    display_name: str = ""          # human-friendly name for the UI
    purpose: str = ""               # what this slide is for (1-2 sentences)
    visual_description: str = ""    # what the slide looks like
    use_cases: list[str] = field(default_factory=list)
    best_for: str = ""              # one-liner: what content fits best
    not_suitable_for: str = ""      # one-liner: what doesn't fit
    content_slots: list[ContentSlot] = field(default_factory=list)
    thumbnail_path: str = ""        # path to slide thumbnail PNG
    fixed_elements: list[dict] = field(default_factory=list)
    layout_notes: str = ""


@dataclass
class SlideCatalog:
    """A catalog of slide types from a single template."""
    template_name: str
    source_pptx: str
    total_slides: int
    slide_types: list[SlideType]
    catalog_dir: str = ""
    analyzed_at: str = ""
    user_instructions: str = ""

    def get_slide_type(self, slide_id: str) -> SlideType | None:
        for st in self.slide_types:
            if st.slide_id == slide_id:
                return st
        return None

    def get_by_index(self, slide_index: int) -> SlideType | None:
        for st in self.slide_types:
            if st.slide_index == slide_index:
                return st
        return None

    def summary(self) -> str:
        """Return a text summary of all slide types for the LLM."""
        lines = [f"Template: {self.template_name} ({self.total_slides} slides)\n"]
        if self.user_instructions:
            lines.append(f"TEMPLATE INSTRUCTIONS (from user — follow these strictly):\n{self.user_instructions}\n")
        for st in self.slide_types:
            lines.append(f"[{st.slide_id}] slide_index={st.slide_index} | {st.slide_type} — {st.purpose}")
            lines.append(f"  Best for: {st.best_for}")
            lines.append(f"  Use cases: {', '.join(st.use_cases[:3])}")
            lines.append(f"  Content slots (use shape_name in modifications):")
            for s in st.content_slots:
                lines.append(f"    - slot_name=\"{s.slot_name}\" shape_name=\"{s.shape_name}\" accepts={s.accepts}")
            if st.fixed_elements:
                lines.append(f"  Fixed elements (DO NOT modify or remove — these are branding/decoration):")
                for fe in st.fixed_elements:
                    desc = fe.get("description", fe.get("shape_name", "unknown"))
                    lines.append(f"    - {desc}")
            lines.append("")
        return "\n".join(lines)


def save_catalog(catalog: SlideCatalog, output_dir: str):
    """Save catalog to JSON + ensure thumbnails are in place."""
    os.makedirs(output_dir, exist_ok=True)
    catalog.catalog_dir = output_dir

    # Save catalog JSON
    data = {
        "template_name": catalog.template_name,
        "source_pptx": catalog.source_pptx,
        "total_slides": catalog.total_slides,
        "analyzed_at": catalog.analyzed_at,
        "slide_types": [],
    }
    for st in catalog.slide_types:
        st_dict = {
            "slide_id": st.slide_id,
            "slide_index": st.slide_index,
            "slide_type": st.slide_type,
            "display_name": st.display_name,
            "purpose": st.purpose,
            "visual_description": st.visual_description,
            "use_cases": st.use_cases,
            "best_for": st.best_for,
            "not_suitable_for": st.not_suitable_for,
            "content_slots": [asdict(s) for s in st.content_slots],
            "thumbnail_path": st.thumbnail_path,
            "fixed_elements": st.fixed_elements,
            "layout_notes": st.layout_notes,
        }
        data["slide_types"].append(st_dict)

    with open(os.path.join(output_dir, "catalog.json"), "w") as f:
        json.dump(data, f, indent=2)


def load_catalog(catalog_dir: str) -> SlideCatalog:
    """Load a catalog from its directory."""
    with open(os.path.join(catalog_dir, "catalog.json")) as f:
        data = json.load(f)

    slide_types = []
    for st_data in data.get("slide_types", []):
        slots = [ContentSlot(**s) for s in st_data.get("content_slots", [])]
        slide_types.append(SlideType(
            slide_id=st_data["slide_id"],
            slide_index=st_data["slide_index"],
            slide_type=st_data["slide_type"],
            display_name=st_data.get("display_name", st_data.get("slide_type", "")),
            purpose=st_data.get("purpose", ""),
            visual_description=st_data.get("visual_description", ""),
            use_cases=st_data.get("use_cases", []),
            best_for=st_data.get("best_for", ""),
            not_suitable_for=st_data.get("not_suitable_for", ""),
            content_slots=slots,
            thumbnail_path=st_data.get("thumbnail_path", ""),
            fixed_elements=st_data.get("fixed_elements", []),
            layout_notes=st_data.get("layout_notes", ""),
        ))

    return SlideCatalog(
        template_name=data["template_name"],
        source_pptx=data["source_pptx"],
        total_slides=data["total_slides"],
        slide_types=slide_types,
        catalog_dir=catalog_dir,
        analyzed_at=data.get("analyzed_at", ""),
    )


def list_catalogs(output_dir: str) -> list[dict]:
    """List all available catalogs in the output directory."""
    catalogs = []
    catalogs_dir = os.path.join(output_dir, "catalogs")
    if not os.path.exists(catalogs_dir):
        return catalogs
    for name in sorted(os.listdir(catalogs_dir)):
        cat_dir = os.path.join(catalogs_dir, name)
        cat_file = os.path.join(cat_dir, "catalog.json")
        if os.path.isfile(cat_file):
            with open(cat_file) as f:
                data = json.load(f)
            # Find first thumbnail
            thumb_dir = os.path.join(cat_dir, "thumbnails")
            first_thumb = ""
            if os.path.isdir(thumb_dir):
                thumbs = sorted(os.listdir(thumb_dir))
                if thumbs:
                    first_thumb = os.path.join(thumb_dir, thumbs[0])
            catalogs.append({
                "name": data.get("template_name", name),
                "dir": cat_dir,
                "slides": data.get("total_slides", 0),
                "first_thumbnail": first_thumb,
            })
    return catalogs
