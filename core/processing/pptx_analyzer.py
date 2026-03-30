"""PPTX template introspection — scans slide layouts, placeholders, and shapes."""

from typing import Any, Dict, List

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER


# Map placeholder type enum values to readable strings
_PH_TYPE_NAMES = {
    PP_PLACEHOLDER.TITLE: "TITLE",
    PP_PLACEHOLDER.CENTER_TITLE: "CENTER_TITLE",
    PP_PLACEHOLDER.SUBTITLE: "SUBTITLE",
    PP_PLACEHOLDER.BODY: "BODY",
    PP_PLACEHOLDER.OBJECT: "OBJECT",
    PP_PLACEHOLDER.TABLE: "TABLE",
    PP_PLACEHOLDER.CHART: "CHART",
    PP_PLACEHOLDER.BITMAP: "PICTURE",
    PP_PLACEHOLDER.MEDIA_CLIP: "MEDIA",
    PP_PLACEHOLDER.ORG_CHART: "ORG_CHART",
    PP_PLACEHOLDER.DATE: "DATE",
    PP_PLACEHOLDER.FOOTER: "FOOTER",
    PP_PLACEHOLDER.SLIDE_NUMBER: "SLIDE_NUMBER",
}


def _ph_type_label(ph_type) -> str:
    """Return a human-readable placeholder type string."""
    return _PH_TYPE_NAMES.get(ph_type, str(ph_type))


def _shape_type_label(shape_type) -> str:
    """Return a human-readable shape type string."""
    try:
        return MSO_SHAPE_TYPE(shape_type).name
    except (ValueError, KeyError):
        return str(shape_type)


class PptxAnalyzer:
    """Scans a PPTX template and produces a structured JSON catalog of its layouts."""

    def introspect(self, pptx_path: str) -> Dict[str, Any]:
        """Analyse a PPTX file and return a catalog of its slide layouts.

        Args:
            pptx_path: Path to the .pptx file on disk.

        Returns:
            A dict with ``slide_width_emu``, ``slide_height_emu``, and a
            ``layouts`` list describing every slide layout in the template.
        """
        prs = Presentation(pptx_path)

        catalog: Dict[str, Any] = {
            "slide_width_emu": int(prs.slide_width),
            "slide_height_emu": int(prs.slide_height),
            "layouts": [],
        }

        for idx, layout in enumerate(prs.slide_layouts):
            layout_info = self._analyze_layout(idx, layout)
            catalog["layouts"].append(layout_info)

        return catalog

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _analyze_layout(self, index: int, layout) -> Dict[str, Any]:
        """Extract metadata for a single slide layout."""
        placeholders: List[Dict[str, Any]] = []
        static_shapes: List[Dict[str, Any]] = []

        for shape in layout.shapes:
            if shape.is_placeholder:
                ph_fmt = shape.placeholder_format
                placeholders.append({
                    "idx": ph_fmt.idx,
                    "type": _ph_type_label(ph_fmt.type),
                    "name": shape.name,
                    "left": int(shape.left) if shape.left is not None else 0,
                    "top": int(shape.top) if shape.top is not None else 0,
                    "width": int(shape.width) if shape.width is not None else 0,
                    "height": int(shape.height) if shape.height is not None else 0,
                })
            else:
                static_shapes.append({
                    "name": shape.name,
                    "shape_type": _shape_type_label(shape.shape_type),
                    "left": int(shape.left) if shape.left is not None else 0,
                    "top": int(shape.top) if shape.top is not None else 0,
                    "width": int(shape.width) if shape.width is not None else 0,
                    "height": int(shape.height) if shape.height is not None else 0,
                })

        return {
            "index": index,
            "name": layout.name,
            "placeholders": placeholders,
            "static_shapes": static_shapes,
        }
