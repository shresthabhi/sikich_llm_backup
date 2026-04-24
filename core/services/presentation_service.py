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


class PresentationMergeError(RuntimeError):
    """Raised when _merge_modifications cannot resolve any affected position.

    Surfaces the "apply runs but nothing changes" silent failure as a real
    error so the UI can show it instead of briefly blinking and staying idle.
    """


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

    def update_template_instructions(self, template_id: str, instructions: str):
        """Save user-provided instructions for a template."""
        catalog_data = self._repo.get_template_catalog(template_id)
        if not catalog_data:
            raise FileNotFoundError(f"Template '{template_id}' not found")
        catalog_data["user_instructions"] = instructions
        self._repo.update_template_catalog(template_id, catalog_data)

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

        # Check for content overflow and split slides if needed
        lineup, slide_contents, content_list, selected_indices = self._check_and_split_overflow(
            lineup, content_list, selected_indices
        )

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

        pass1, remaining = PptxValidator().fix(output_path)
        self._log_validator_issues(pass1, remaining, deck_id)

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

        # Persist deck state for future modifications
        deck_state = {
            "template_id": template_id,
            "lineup": lineup,
            "slide_contents": slide_contents,
            "original_content": content,
            "working_content": content,
            "version": 1,
        }
        self._repo.save_deck_state(deck_id, deck_state)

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

    # ── Deck Modification ──────────────────────────────────────────

    def modify_presentation_steps(self, deck_id: str, user_message: str,
                                   active_slide_index: int | None = None,
                                   chat_history: list[dict] | None = None):
        """Modify an existing presentation, yielding progress dicts."""
        from ..presentation.slide_agent import interpret_modification

        yield {"step": "loading", "message": "Loading current deck...", "progress": 0.05}

        deck_state = self._repo.get_deck_state(deck_id)
        if not deck_state:
            yield {"step": "error", "message": "Deck state not found. Try regenerating the deck."}
            return

        template_id = deck_state["template_id"]

        # Handle "regenerate" — re-run full generation with working content
        lower_msg = user_message.lower()
        if any(kw in lower_msg for kw in ["regenerate", "start over", "redo all", "recreate", "regenerate from original"]):
            working = deck_state.get("working_content", deck_state.get("original_content", ""))
            if working:
                yield {"step": "regenerating", "message": "Regenerating from content...", "progress": 0.1}
                yield from self.generate_presentation_steps(template_id, working)
                return
            else:
                yield {"step": "error", "message": "No original content stored. Please paste your content again."}
                return
        catalog_data = self._repo.get_template_catalog(template_id)
        if not catalog_data:
            yield {"step": "error", "message": f"Template '{template_id}' not found"}
            return

        catalog = self._reconstruct_catalog(catalog_data, template_id)

        yield {"step": "interpreting", "message": "Understanding your request...", "progress": 0.1}

        result = interpret_modification(
            self._llm, catalog, deck_state, user_message, active_slide_index, chat_history
        )

        if "error" in result:
            yield {"step": "error", "message": result["error"]}
            return

        llm_lineup = result.get("lineup", [])
        llm_contents = result.get("slide_contents", {})
        operation = result.get("operation", "unknown")
        description = result.get("description", "Slides updated")
        affected = result.get("affected_positions", [])

        # Question/feedback — respond without rebuilding the deck
        if operation == "question":
            yield {
                "step": "done",
                "message": description,
                "progress": 1.0,
                "result": {"deck_id": deck_id, "total_slides": len(deck_state.get("lineup", []))},
                "description": description,
                "affected_slides": [],
            }
            return

        # Preview — store pending modifications, don't build yet
        if operation == "preview":
            deck_state["pending_modifications"] = {
                "lineup": llm_lineup,
                "slide_contents": llm_contents,
                "steps": result.get("steps", []),
                "affected_positions": affected,
            }
            self._repo.save_deck_state(deck_id, deck_state)

            yield {
                "step": "done",
                "message": description,
                "progress": 1.0,
                "result": {"deck_id": deck_id, "total_slides": len(deck_state.get("lineup", []))},
                "description": description,
                "affected_slides": [],
                "is_preview": True,
                "steps": result.get("steps", []),
            }
            return

        # Apply confirmed — use stored pending modifications
        if operation == "apply_confirmed":
            pending = deck_state.get("pending_modifications")
            if not pending:
                yield {"step": "error", "message": "No pending changes to apply. Please describe what you'd like to change."}
                return
            llm_lineup = pending["lineup"]
            llm_contents = pending["slide_contents"]
            affected = pending["affected_positions"]
            # Detect if pending includes structural changes
            has_structural = any(
                s.get("operation_type") in ("slide_delete", "slide_add", "slide_reorder")
                for s in pending.get("steps", [])
            )
            operation = "slide_add" if has_structural else "content_edit"
            # Clear pending before building
            deck_state.pop("pending_modifications", None)

        original_lineup = deck_state.get("lineup", [])
        original_contents = deck_state.get("slide_contents", {})

        # Merge LLM output with original state
        try:
            new_lineup, new_contents = self._merge_modifications(
                llm_lineup, llm_contents, original_lineup, original_contents, affected, operation
            )
        except PresentationMergeError as exc:
            self.logger.error(f"modify_presentation_steps: merge failed: {exc}")
            yield {
                "step": "error",
                "message": (
                    "Could not apply the requested changes — the generated "
                    "modifications don't line up with the target slides. "
                    "Please rephrase the change."
                ),
            }
            return

        if not new_lineup:
            yield {"step": "error", "message": "No slides in updated deck"}
            return

        # Build the PPTX
        yield from self._execute_build_pipeline(
            deck_id, template_id, catalog, new_lineup, new_contents, deck_state, affected, description, result
        )

    def apply_pending_modifications_steps(self, deck_id: str, step_indices: list[int] | None = None):
        """Apply stored pending modifications without an LLM call."""
        yield {"step": "loading", "message": "Loading pending changes...", "progress": 0.05}

        deck_state = self._repo.get_deck_state(deck_id)
        if not deck_state:
            yield {"step": "error", "message": "Deck state not found."}
            return

        pending = deck_state.get("pending_modifications")
        if not pending:
            yield {"step": "error", "message": "No pending changes found."}
            return

        template_id = deck_state["template_id"]
        catalog_data = self._repo.get_template_catalog(template_id)
        if not catalog_data:
            yield {"step": "error", "message": f"Template '{template_id}' not found"}
            return

        catalog = self._reconstruct_catalog(catalog_data, template_id)
        original_lineup = deck_state.get("lineup", [])
        original_contents = deck_state.get("slide_contents", {})

        llm_lineup = pending["lineup"]
        llm_contents = pending["slide_contents"]
        affected = pending["affected_positions"]

        # If step_indices specified, filter affected to only those steps
        if step_indices is not None:
            steps = pending.get("steps", [])
            filtered_affected = []
            for idx in step_indices:
                if idx < len(steps):
                    filtered_affected.extend(steps[idx].get("affected_positions", []))
            affected = list(set(filtered_affected))

        # Determine operation type from steps
        has_structural = any(
            s.get("operation_type") in ("slide_delete", "slide_add", "slide_reorder")
            for s in pending.get("steps", [])
            if step_indices is None or s.get("step_index") in step_indices
        )
        operation = "slide_add" if has_structural else "content_edit"

        try:
            new_lineup, new_contents = self._merge_modifications(
                llm_lineup, llm_contents, original_lineup, original_contents, affected, operation
            )
        except PresentationMergeError as exc:
            self.logger.error(f"apply_pending_modifications_steps: merge failed: {exc}")
            yield {
                "step": "error",
                "message": (
                    "Could not apply the previewed changes — the generated "
                    "modifications don't line up with the target slides. "
                    "Please re-request the change."
                ),
            }
            return

        # Clear pending
        deck_state.pop("pending_modifications", None)

        yield from self._execute_build_pipeline(
            deck_id, template_id, catalog, new_lineup, new_contents, deck_state, affected, "Changes applied"
        )

    def _log_validator_issues(self, pass1_issues, remaining_issues, deck_id: str) -> None:
        """Summarize PptxValidator output at INFO level.

        The validator already detects out-of-bounds shapes, text overflow, table
        cell overflow, and text-shape overlap, and auto-fixes the first three.
        Overlap is report-only (auto_fixable=False) — it surfaces here so the
        user can spot layout issues in the logs instead of them being silently
        dropped by the old call site.
        """
        total = len(pass1_issues)
        if not total:
            self.logger.info(f"Validator[{deck_id}]: clean (no issues)")
            return
        by_type: dict[str, int] = {}
        overlap_samples: list[str] = []
        unfixed: list[str] = []
        for iss in pass1_issues:
            by_type[iss.issue_type] = by_type.get(iss.issue_type, 0) + 1
            if iss.issue_type == "text_overlap" and len(overlap_samples) < 5:
                overlap_samples.append(
                    f"slide {iss.slide_index + 1} [{iss.shape_name}] {iss.description}"
                )
            if not iss.fix_applied and iss.auto_fixable:
                unfixed.append(f"{iss.issue_type} on slide {iss.slide_index + 1} [{iss.shape_name}]")

        self.logger.info(
            f"Validator[{deck_id}]: {total} issue(s) detected, "
            f"breakdown={by_type}, remaining_after_fix={len(remaining_issues)}"
        )
        for sample in overlap_samples:
            self.logger.warning(f"Validator[{deck_id}] overlap: {sample}")
        if unfixed:
            self.logger.warning(
                f"Validator[{deck_id}]: {len(unfixed)} auto-fixable issues had no fix applied"
            )

    def _merge_modifications(self, llm_lineup, llm_contents, original_lineup, original_contents, affected, operation):
        """Merge LLM output with original state — only use LLM data for affected positions.

        Raises PresentationMergeError when `operation` is a content edit / apply
        AND one or more affected positions have no LLM modifications after all
        key-format fallbacks. Silently keeping the original content in that case
        is the root cause of the "apply does nothing" bug: the PPTX rebuild
        produces identical output but the UI still reports success.
        """
        self.logger.info(f"Merge: operation={operation}, affected={affected}, llm_contents_keys={list(llm_contents.keys())}, llm_lineup_len={len(llm_lineup)}")

        # Normalize LLM content keys once so minor format drift (int vs "3" vs
        # "pos_3") doesn't cause a silent drop. We index by the trailing integer
        # where possible.
        normalized_contents: dict[str, dict] = {}
        for raw_key, val in (llm_contents or {}).items():
            key = str(raw_key).strip()
            normalized_contents[key] = val
            # Strip common prefixes so "pos_3" / "slide_3" match plain "3"
            for prefix in ("pos_", "slide_", "index_", "p"):
                if key.startswith(prefix):
                    normalized_contents[key[len(prefix):]] = val
            # If the key is a quoted integer or has whitespace, also index by the int form
            try:
                normalized_contents[str(int(key))] = val
            except (TypeError, ValueError):
                pass

        def _lookup(pos) -> dict | None:
            for candidate in (str(pos), str(int(pos)) if isinstance(pos, (int, float)) else str(pos)):
                mods = normalized_contents.get(candidate)
                if mods and mods.get("modifications"):
                    return mods
            return None

        if operation in ("content_edit", "bulk_edit", "apply_confirmed") and llm_lineup:
            new_lineup = list(original_lineup)
            new_contents = dict(original_contents)
            missing_positions: list[int] = []
            resolved_positions: list[int] = []
            for pos in affected:
                pos_key = str(pos)
                resolved = _lookup(pos)
                if resolved is not None:
                    new_contents[pos_key] = resolved
                    resolved_positions.append(pos)
                    self.logger.info(
                        f"Merge: position {pos} updated with {len(resolved['modifications'])} modifications"
                    )
                else:
                    missing_positions.append(pos)
                    self.logger.warning(
                        f"Merge: position {pos} has no LLM modifications "
                        f"(tried keys derived from: {list(normalized_contents.keys())[:20]})"
                    )
                # Update lineup entry
                for entry in llm_lineup:
                    if entry.get("pos_key") == pos_key and pos < len(new_lineup):
                        new_lineup[pos] = entry
                        break
            if affected and not resolved_positions:
                # Nothing landed from the LLM — escalate so the caller can
                # surface an error instead of silently rebuilding the same deck.
                raise PresentationMergeError(
                    f"No LLM modifications resolved for any affected position "
                    f"(positions: {missing_positions}). This usually means the "
                    f"preview payload's slide keys don't match the affected "
                    f"positions. LLM keys: {list(normalized_contents.keys())[:20]}"
                )
        elif operation in ("slide_delete", "slide_add", "slide_reorder", "slide_duplicate", "slide_replace"):
            new_lineup = llm_lineup if llm_lineup else original_lineup
            new_contents = {}
            for i, entry in enumerate(new_lineup):
                pos_key = entry.get("pos_key", str(i))
                if i in affected or pos_key in [str(a) for a in affected]:
                    new_contents[pos_key] = llm_contents.get(pos_key, {"modifications": []})
                else:
                    matched = False
                    for orig_entry in original_lineup:
                        orig_pos = orig_entry.get("pos_key", "")
                        if (orig_entry.get("slide_id") == entry.get("slide_id") and
                                orig_pos in original_contents):
                            new_contents[pos_key] = original_contents[orig_pos]
                            matched = True
                            break
                    if not matched:
                        new_contents[pos_key] = llm_contents.get(pos_key, {"modifications": []})
        else:
            new_lineup = llm_lineup if llm_lineup else original_lineup
            new_contents = llm_contents if llm_contents else original_contents

        return new_lineup, new_contents

    def _execute_build_pipeline(self, deck_id, template_id, catalog,
                                 new_lineup, new_contents, deck_state,
                                 affected, description, result=None):
        """Shared pipeline: map shapes → assemble → validate → render → upload → save state."""
        yield {"step": "mapping", "message": "Mapping content to slides...", "progress": 0.4}

        selected_indices = []
        content_list = []
        for i, entry in enumerate(new_lineup):
            st = catalog.get_slide_type(entry["slide_id"])
            if not st:
                continue
            selected_indices.append(st.slide_index)
            raw = new_contents.get(entry.get("pos_key", str(i)), {"modifications": []})
            slot_to_shape = {s.slot_name: s.shape_name for s in st.content_slots}
            fixed = []
            for mod in raw.get("modifications", []):
                mod = dict(mod)
                if mod.get("shape_name", "") in slot_to_shape:
                    mod["shape_name"] = slot_to_shape[mod["shape_name"]]
                fixed.append(mod)
            content_list.append({"modifications": fixed})

        yield {"step": "building", "message": f"Rebuilding {len(selected_indices)} slides...", "progress": 0.5}

        source_path = self._repo.get_source_pptx_path(template_id, self._cache_dir)
        if not source_path:
            yield {"step": "error", "message": "Source template PPTX not found"}
            return

        temp_dir = os.path.join(tempfile.gettempdir(), "ppt_gen", deck_id + "_mod")
        os.makedirs(temp_dir, exist_ok=True)
        output_path = os.path.join(temp_dir, "presentation.pptx")

        engine = PptxEngine()
        engine.assemble_deck(source_path, selected_indices, content_list, output_path)

        yield {"step": "validating", "message": "Checking layout...", "progress": 0.65}
        pass1, remaining = PptxValidator().fix(output_path)
        self._log_validator_issues(pass1, remaining, deck_id)

        yield {"step": "rendering", "message": "Rendering previews...", "progress": 0.75}
        preview_dir = os.path.join(temp_dir, "previews")
        try:
            preview_paths = pptx_to_slide_images(output_path, preview_dir, dpi=150)
        except Exception as e:
            self.logger.warning(f"Preview rendering failed: {e}")
            preview_paths = []

        yield {"step": "uploading", "message": "Saving changes...", "progress": 0.9}

        with open(output_path, "rb") as f:
            pptx_bytes = f.read()
        preview_images = {}
        for i, pp in enumerate(preview_paths):
            with open(pp, "rb") as f:
                preview_images[i] = f.read()

        slides_info = []
        for i, entry in enumerate(new_lineup):
            st = catalog.get_slide_type(entry["slide_id"])
            slides_info.append({
                "index": i,
                "slide_type": st.slide_type if st else "unknown",
                "display_name": st.display_name if st else "",
                "content_preview": entry.get("content_preview", ""),
            })

        metadata = {
            "deck_id": deck_id, "template_id": template_id,
            "template_name": catalog.template_name,
            "total_slides": len(slides_info), "slides": slides_info,
        }
        self._repo.save_deck(deck_id, pptx_bytes, metadata, preview_images)

        content_update = result.get("content_update") if result else None
        new_state = {
            "template_id": template_id,
            "lineup": new_lineup, "slide_contents": new_contents,
            "original_content": deck_state.get("original_content", ""),
            "working_content": content_update if content_update else deck_state.get("working_content", ""),
            "version": deck_state.get("version", 0) + 1,
        }
        self._repo.save_deck_state(deck_id, new_state)

        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)

        yield {
            "step": "done", "message": description, "progress": 1.0,
            "result": metadata, "description": description, "affected_slides": affected,
        }

    # ── Helpers ─────────────────────────────────────────────────────

    def _check_and_split_overflow(self, lineup, content_list, selected_indices):
        """Split slides with too much content into continuation slides."""
        MAX_BULLET_ITEMS = 12
        MAX_TEXT_LEN = 600

        new_lineup = []
        new_contents = {}
        new_content_list = []
        new_selected = []

        for i, (entry, content, idx) in enumerate(zip(lineup, content_list, selected_indices)):
            mods = content.get("modifications", [])

            # Find overflowing modifications
            overflow_mod = None
            for mod in mods:
                action = mod.get("action", "")
                if action == "set_bullet_list" and len(mod.get("items", [])) > MAX_BULLET_ITEMS:
                    overflow_mod = mod
                    break
                elif action == "replace_text" and len(mod.get("new_text", "")) > MAX_TEXT_LEN:
                    overflow_mod = mod
                    break

            if overflow_mod is None:
                # Fits — keep as-is
                pos = str(len(new_lineup))
                new_lineup.append({**entry, "pos_key": pos})
                new_contents[pos] = {"modifications": mods}
                new_content_list.append(content)
                new_selected.append(idx)
            else:
                # Split into two slides
                action = overflow_mod["action"]
                if action == "set_bullet_list":
                    items = overflow_mod["items"]
                    mid = len(items) // 2
                    first_half = items[:mid]
                    second_half = items[mid:]

                    # First slide — first half of bullets
                    first_mods = []
                    for m in mods:
                        if m is overflow_mod:
                            first_mods.append({**m, "items": first_half})
                        else:
                            first_mods.append(m)

                    pos1 = str(len(new_lineup))
                    new_lineup.append({**entry, "pos_key": pos1})
                    new_contents[pos1] = {"modifications": first_mods}
                    new_content_list.append({"modifications": first_mods})
                    new_selected.append(idx)

                    # Continuation slide — same layout, second half
                    title_mod = next(
                        (m for m in mods if m.get("action") == "replace_text"),
                        None,
                    )
                    cont_mods = []
                    if title_mod:
                        cont_mods.append({**title_mod, "new_text": title_mod["new_text"] + " (cont.)"})
                    cont_mods.append({**overflow_mod, "items": second_half})

                    pos2 = str(len(new_lineup))
                    cont_entry = {
                        **entry,
                        "pos_key": pos2,
                        "content_preview": entry.get("content_preview", "") + " (cont.)",
                    }
                    new_lineup.append(cont_entry)
                    new_contents[pos2] = {"modifications": cont_mods}
                    new_content_list.append({"modifications": cont_mods})
                    new_selected.append(idx)

                elif action == "replace_text":
                    # For long text, split at a sentence boundary near the midpoint
                    text = overflow_mod["new_text"]
                    mid = len(text) // 2
                    # Find nearest sentence end near midpoint
                    split_at = text.rfind(". ", 0, mid + 100)
                    if split_at == -1 or split_at < mid - 200:
                        split_at = text.rfind("\n", 0, mid + 100)
                    if split_at == -1:
                        split_at = mid
                    else:
                        split_at += 1  # include the period/newline

                    first_text = text[:split_at].strip()
                    second_text = text[split_at:].strip()

                    first_mods = []
                    for m in mods:
                        if m is overflow_mod:
                            first_mods.append({**m, "new_text": first_text})
                        else:
                            first_mods.append(m)

                    pos1 = str(len(new_lineup))
                    new_lineup.append({**entry, "pos_key": pos1})
                    new_contents[pos1] = {"modifications": first_mods}
                    new_content_list.append({"modifications": first_mods})
                    new_selected.append(idx)

                    title_mod = next(
                        (m for m in mods if m.get("action") == "replace_text" and m is not overflow_mod),
                        None,
                    )
                    cont_mods = []
                    if title_mod:
                        cont_mods.append({**title_mod, "new_text": title_mod["new_text"] + " (cont.)"})
                    cont_mods.append({**overflow_mod, "new_text": second_text})

                    pos2 = str(len(new_lineup))
                    cont_entry = {
                        **entry,
                        "pos_key": pos2,
                        "content_preview": entry.get("content_preview", "") + " (cont.)",
                    }
                    new_lineup.append(cont_entry)
                    new_contents[pos2] = {"modifications": cont_mods}
                    new_content_list.append({"modifications": cont_mods})
                    new_selected.append(idx)
                else:
                    # Unknown overflow type — keep as-is
                    pos = str(len(new_lineup))
                    new_lineup.append({**entry, "pos_key": pos})
                    new_contents[pos] = {"modifications": mods}
                    new_content_list.append(content)
                    new_selected.append(idx)

        return new_lineup, new_contents, new_content_list, new_selected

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
            source_pptx="",
            total_slides=catalog_data.get("total_slides", 0),
            slide_types=slide_types,
            analyzed_at=catalog_data.get("analyzed_at", ""),
            user_instructions=catalog_data.get("user_instructions", ""),
        )
