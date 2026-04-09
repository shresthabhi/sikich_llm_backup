"""Presentation Service — template management, slide generation, deck assembly."""

import json
import os
import tempfile
import uuid
from typing import Callable

from ..services.base_service import BaseService
from ..repositories.presentation_repository import PresentationRepository
from ..presentation.slide_catalog import SlideCatalog, SlideType, ContentSlot, load_catalog, save_catalog
from ..presentation.slide_agent import propose_and_generate
from ..presentation.pptx_engine import PptxEngine
from ..presentation.pptx_validator import PptxValidator
from ..presentation.template_detector import TemplateDetector, pptx_to_slide_images
from ..presentation.catalog_builder import build_catalog


class PresentationService(BaseService):
    """Service for template management and presentation generation."""

    def __init__(self, llm_provider, repository: PresentationRepository):
        super().__init__("PresentationService")
        self._llm = llm_provider.smart_llm
        self._repo = repository
        self._cache_dir = os.path.join(tempfile.gettempdir(), "ppt_gen_cache")
        os.makedirs(self._cache_dir, exist_ok=True)

    # ── Template Management ─────────────────────────────────────────

    def list_templates(self) -> list[dict]:
        return self._repo.list_templates()

    def get_template(self, template_id: str) -> dict:
        catalog_data = self._repo.get_template_catalog(template_id)
        if not catalog_data:
            raise FileNotFoundError(f"Template '{template_id}' not found")

        # Add thumbnail URLs
        slide_types = catalog_data.get("slide_types", [])
        for st in slide_types:
            st["thumbnail_url"] = f"/api/presentations/templates/{template_id}/thumbnail/{st.get('slide_index', 0)}"

        return catalog_data

    def get_template_thumbnail_url(self, template_id: str, slide_index: int) -> str | None:
        return self._repo.get_template_thumbnail_url(template_id, slide_index)

    def register_template(self, pptx_path: str, template_name: str,
                          progress_callback: Callable = None):
        """Register a new template: detect, analyze with LLM, store in Azure."""
        if progress_callback:
            progress_callback("Detecting template structure...", 0.05)

        # Build catalog in a temp dir (thumbnails live there until uploaded)
        from dataclasses import asdict

        with tempfile.TemporaryDirectory() as tmp_dir:
            catalog = build_catalog(
                self._llm, pptx_path, tmp_dir,
                template_name=template_name,
                progress_callback=progress_callback,
            )

            if progress_callback:
                progress_callback("Saving to cloud storage...", 0.9)

            template_id = template_name.replace(" ", "_").replace("/", "_")[:60]

            # Read source PPTX bytes
            with open(pptx_path, "rb") as f:
                source_bytes = f.read()

            # Read thumbnail bytes (must happen before tmp_dir is cleaned up)
            thumbnails = {}
            for st in catalog.slide_types:
                if st.thumbnail_path and os.path.exists(st.thumbnail_path):
                    with open(st.thumbnail_path, "rb") as f:
                        thumbnails[st.slide_index] = f.read()

            # Build catalog data dict
            catalog_data = {
                "template_name": catalog.template_name,
                "source_pptx": pptx_path,
                "total_slides": catalog.total_slides,
                "analyzed_at": catalog.analyzed_at,
                "slide_types": [
                    {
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
                        "fixed_elements": st.fixed_elements,
                        "layout_notes": st.layout_notes,
                    }
                    for st in catalog.slide_types
                ],
            }

            # Save to repository
            self._repo.save_template(template_id, catalog_data, source_bytes, thumbnails)

        if progress_callback:
            progress_callback("Template registered!", 1.0)

        return self.get_template(template_id)

    def delete_template(self, template_id: str) -> bool:
        return self._repo.delete_template(template_id)

    # ── Presentation Generation ─────────────────────────────────────

    def generate_presentation_steps(self, template_id: str, content: str):
        """Generate a presentation, yielding progress dicts at each step."""

        yield {"step": "loading", "message": "Loading template...", "progress": 0.05}

        # Load catalog from repository
        catalog_data = self._repo.get_template_catalog(template_id)
        if not catalog_data:
            yield {"step": "error", "message": f"Template '{template_id}' not found"}
            return

        # Reconstruct SlideCatalog object from stored data
        catalog = self._reconstruct_catalog(catalog_data, template_id)

        yield {"step": "analyzing", "message": f"Analyzing content for {len(catalog.slide_types)} slide types...", "progress": 0.1}

        # Generate slide lineup + content using LLM
        result = propose_and_generate(self._llm, catalog, content)

        if "error" in result:
            yield {"step": "error", "message": result["error"]}
            return

        lineup = result["lineup"]
        slide_contents = result["slide_contents"]

        yield {"step": "mapping", "message": f"Selected {len(lineup)} slides. Mapping content...", "progress": 0.5}

        # Map slot_name → shape_name
        selected_indices = []
        content_list = []
        for i, entry in enumerate(lineup):
            st = catalog.get_slide_type(entry["slide_id"])
            if not st:
                continue
            selected_indices.append(st.slide_index)
            raw = slide_contents.get(entry.get("pos_key", str(i)), {"modifications": []})
            slot_to_shape = {s.slot_name: s.shape_name for s in st.content_slots}
            fixed = []
            for mod in raw.get("modifications", []):
                mod = dict(mod)
                if mod.get("shape_name", "") in slot_to_shape:
                    mod["shape_name"] = slot_to_shape[mod["shape_name"]]
                fixed.append(mod)
            content_list.append({"modifications": fixed})

        yield {"step": "building", "message": f"Building {len(selected_indices)} slides...", "progress": 0.6}

        # Download source PPTX to local cache
        source_path = self._repo.get_source_pptx_path(template_id, self._cache_dir)
        if not source_path:
            yield {"step": "error", "message": "Source template PPTX not found in storage"}
            return

        # Generate PPTX
        deck_id = str(uuid.uuid4())[:8]
        temp_dir = os.path.join(tempfile.gettempdir(), "ppt_gen", deck_id)
        os.makedirs(temp_dir, exist_ok=True)
        output_path = os.path.join(temp_dir, "presentation.pptx")

        engine = PptxEngine()
        engine.assemble_deck(source_path, selected_indices, content_list, output_path)

        yield {"step": "validating", "message": "Checking layout...", "progress": 0.75}

        PptxValidator().fix(output_path)

        yield {"step": "rendering", "message": "Rendering previews...", "progress": 0.85}

        # Render preview images
        preview_dir = os.path.join(temp_dir, "previews")
        try:
            preview_paths = pptx_to_slide_images(output_path, preview_dir, dpi=150)
        except Exception as e:
            self.logger.warning(f"Preview rendering failed: {e}")
            preview_paths = []

        yield {"step": "uploading", "message": "Saving to cloud...", "progress": 0.9}

        # Upload to Azure Blob
        with open(output_path, "rb") as f:
            pptx_bytes = f.read()

        preview_images = {}
        for i, pp in enumerate(preview_paths):
            with open(pp, "rb") as f:
                preview_images[i] = f.read()

        slides_info = []
        for i, entry in enumerate(lineup):
            st = catalog.get_slide_type(entry["slide_id"])
            slides_info.append({
                "index": i,
                "slide_type": st.slide_type if st else "unknown",
                "display_name": st.display_name if st else "",
                "content_preview": entry.get("content_preview", ""),
            })

        metadata = {
            "deck_id": deck_id,
            "template_id": template_id,
            "template_name": catalog.template_name,
            "total_slides": len(slides_info),
            "slides": slides_info,
        }

        self._repo.save_deck(deck_id, pptx_bytes, metadata, preview_images)

        # Cleanup temp files
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

        yield {"step": "done", "message": "Presentation ready!", "progress": 1.0, "result": metadata}

    # ── Deck Access ─────────────────────────────────────────────────

    def get_deck_metadata(self, deck_id: str) -> dict:
        meta = self._repo.get_deck_metadata(deck_id)
        if not meta:
            raise FileNotFoundError(f"Deck '{deck_id}' not found")
        return meta

    def get_deck_download_url(self, deck_id: str) -> str | None:
        return self._repo.get_deck_download_url(deck_id)

    def get_deck_slide_preview_url(self, deck_id: str, slide_index: int) -> str | None:
        return self._repo.get_deck_slide_preview_url(deck_id, slide_index)

    # ── Helpers ─────────────────────────────────────────────────────

    def _reconstruct_catalog(self, catalog_data: dict, template_id: str) -> SlideCatalog:
        """Reconstruct a SlideCatalog object from stored JSON."""
        slide_types = []
        for st_data in catalog_data.get("slide_types", []):
            slots = [ContentSlot(**s) for s in st_data.get("content_slots", [])]
            slide_types.append(SlideType(
                slide_id=st_data["slide_id"],
                slide_index=st_data["slide_index"],
                slide_type=st_data["slide_type"],
                display_name=st_data.get("display_name", ""),
                purpose=st_data.get("purpose", ""),
                visual_description=st_data.get("visual_description", ""),
                use_cases=st_data.get("use_cases", []),
                best_for=st_data.get("best_for", ""),
                not_suitable_for=st_data.get("not_suitable_for", ""),
                content_slots=slots,
                fixed_elements=st_data.get("fixed_elements", []),
                layout_notes=st_data.get("layout_notes", ""),
            ))

        return SlideCatalog(
            template_name=catalog_data.get("template_name", template_id),
            source_pptx="",  # Will be downloaded from blob when needed
            total_slides=catalog_data.get("total_slides", 0),
            slide_types=slide_types,
            analyzed_at=catalog_data.get("analyzed_at", ""),
        )
