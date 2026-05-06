"""
PPTX Validator — checks generated presentations for overflow, sizing, and boundary issues.
Runs purely on code logic (no LLM). Fixes issues automatically.

Usage:
    validator = PptxValidator()
    issues = validator.validate(pptx_path)
    if issues:
        validator.fix(pptx_path, output_path)
"""

from dataclasses import dataclass, field
from pptx import Presentation
from pptx.util import Emu, Pt, Inches
from pptx.enum.shapes import MSO_SHAPE_TYPE


@dataclass
class Issue:
    slide_index: int
    shape_name: str
    issue_type: str      # "out_of_bounds", "text_overflow", "font_too_large", "table_text_overflow"
    severity: str        # "critical", "warning"
    description: str
    auto_fixable: bool = True
    fix_applied: str = ""


# -- Constants for estimation ----------------------------------------

# Average character width as fraction of font size (EMU)
# Using a generous ratio — PowerPoint wraps well, better to under-detect than over-fix
AVG_CHAR_WIDTH_RATIO = 0.50

# Line height as fraction of font size
LINE_HEIGHT_RATIO = 1.25

# Maximum font size for table cells (in EMU)
MAX_TABLE_FONT_EMU = Pt(14)

# Minimum readable font size — never go below this
MIN_FONT_EMU = Pt(8)

# Padding inside text boxes (approximate)
TEXT_BOX_PADDING_EMU = Emu(45720)  # ~0.05 inches each side

# Only flag overflow if text exceeds capacity by this factor
OVERFLOW_THRESHOLD = 1.3  # 30% over = flag, under = trust PowerPoint wrapping


class PptxValidator:
    """Validates and auto-fixes PPTX presentation issues."""

    def validate(self, pptx_path: str) -> list[Issue]:
        """Scan a PPTX for issues. Returns list of Issue objects."""
        prs = Presentation(pptx_path)
        slide_w = prs.slide_width
        slide_h = prs.slide_height
        issues = []

        for slide_idx, slide in enumerate(prs.slides):
            for shape in slide.shapes:
                # 1. Boundary check
                issues.extend(self._check_bounds(slide_idx, shape, slide_w, slide_h))

                # 2. Text overflow check
                if shape.has_text_frame:
                    issues.extend(self._check_text_overflow(slide_idx, shape))

                # 3. Table checks
                if shape.has_table:
                    issues.extend(self._check_table(slide_idx, shape))

                # 4. Group children
                if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                    for child in shape.shapes:
                        if child.has_text_frame:
                            issues.extend(self._check_text_overflow(slide_idx, child))

            # 5. Text overlap detection
            issues.extend(self._check_text_overlaps(slide_idx, slide))

        return issues

    def fix(self, pptx_path: str, output_path: str = None) -> tuple[list[Issue], list[Issue]]:
        """
        Validate, fix issues, validate again. Returns (initial_issues, remaining_issues).

        Runs two passes:
          Pass 1: detect + fix
          Pass 2: detect again (verify fixes worked, catch anything new)
        """
        if output_path is None:
            output_path = pptx_path

        # Pass 1: detect and fix
        prs = Presentation(pptx_path)
        slide_w = prs.slide_width
        slide_h = prs.slide_height
        pass1_issues = []

        for slide_idx, slide in enumerate(prs.slides):
            for shape in slide.shapes:
                pass1_issues.extend(self._check_and_fix_bounds(slide_idx, shape, slide_w, slide_h))
                if shape.has_text_frame:
                    pass1_issues.extend(self._check_and_fix_text_overflow(slide_idx, shape))
                if shape.has_table:
                    pass1_issues.extend(self._check_and_fix_table(slide_idx, shape))
                if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                    for child in shape.shapes:
                        if child.has_text_frame:
                            pass1_issues.extend(self._check_and_fix_text_overflow(slide_idx, child))

        prs.save(output_path)

        # Pass 2: validate the fixed file
        pass2_issues = self.validate(output_path)

        # If pass 2 still has issues, try fixing again
        if pass2_issues:
            prs2 = Presentation(output_path)
            slide_w2 = prs2.slide_width
            slide_h2 = prs2.slide_height

            for slide_idx, slide in enumerate(prs2.slides):
                for shape in slide.shapes:
                    self._check_and_fix_bounds(slide_idx, shape, slide_w2, slide_h2)
                    if shape.has_text_frame:
                        self._check_and_fix_text_overflow(slide_idx, shape)
                    if shape.has_table:
                        self._check_and_fix_table(slide_idx, shape)

            prs2.save(output_path)
            pass2_issues = self.validate(output_path)

        return pass1_issues, pass2_issues

    # -- Boundary checks -----------------------------------------------

    def _check_bounds(self, slide_idx, shape, slide_w, slide_h) -> list[Issue]:
        issues = []
        left = shape.left or 0
        top = shape.top or 0
        width = shape.width or 0
        height = shape.height or 0

        right = left + width
        bottom = top + height

        if right > slide_w:
            overflow_in = (right - slide_w) / 914400
            issues.append(Issue(
                slide_index=slide_idx, shape_name=shape.name,
                issue_type="out_of_bounds",
                severity="critical" if overflow_in > 0.5 else "warning",
                description=f"Shape extends {overflow_in:.2f}\" past right edge of slide",
            ))

        if bottom > slide_h:
            overflow_in = (bottom - slide_h) / 914400
            issues.append(Issue(
                slide_index=slide_idx, shape_name=shape.name,
                issue_type="out_of_bounds",
                severity="critical" if overflow_in > 0.5 else "warning",
                description=f"Shape extends {overflow_in:.2f}\" past bottom edge of slide",
            ))

        if left < 0:
            issues.append(Issue(
                slide_index=slide_idx, shape_name=shape.name,
                issue_type="out_of_bounds", severity="warning",
                description=f"Shape starts {abs(left)/914400:.2f}\" before left edge",
            ))

        if top < 0:
            issues.append(Issue(
                slide_index=slide_idx, shape_name=shape.name,
                issue_type="out_of_bounds", severity="warning",
                description=f"Shape starts {abs(top)/914400:.2f}\" above top edge",
            ))

        return issues

    def _check_and_fix_bounds(self, slide_idx, shape, slide_w, slide_h) -> list[Issue]:
        issues = self._check_bounds(slide_idx, shape, slide_w, slide_h)
        for issue in issues:
            if not issue.auto_fixable:
                continue

            left = shape.left or 0
            top = shape.top or 0
            width = shape.width or 0
            height = shape.height or 0

            # Fix: shrink or move the shape to fit
            if left + width > slide_w:
                # Try shrinking width first
                max_w = slide_w - left
                if max_w > Inches(1):  # don't shrink too much
                    shape.width = max_w
                    issue.fix_applied = f"Shrunk width to {max_w/914400:.1f}\""
                else:
                    # Move left
                    shape.left = max(0, slide_w - width)
                    issue.fix_applied = f"Moved left to fit"

            if top + height > slide_h:
                max_h = slide_h - top
                if max_h > Inches(0.5):
                    shape.height = max_h
                    issue.fix_applied = f"Shrunk height to {max_h/914400:.1f}\""
                else:
                    shape.top = max(0, slide_h - height)
                    issue.fix_applied = f"Moved up to fit"

            if left < 0:
                shape.left = 0
                issue.fix_applied = "Moved to left edge"
            if top < 0:
                shape.top = 0
                issue.fix_applied = "Moved to top edge"

        return issues

    # -- Text overflow checks ------------------------------------------

    def _estimate_text_fits(self, text: str, font_size_emu: int, box_width: int, box_height: int) -> dict:
        """Estimate whether text fits in a box. Returns fit info."""
        if not text.strip() or not font_size_emu or font_size_emu <= 0:
            return {"fits": True, "lines_needed": 0, "lines_available": 0}

        usable_w = box_width - (TEXT_BOX_PADDING_EMU * 2)
        usable_h = box_height - (TEXT_BOX_PADDING_EMU * 2)

        if usable_w <= 0 or usable_h <= 0:
            return {"fits": False, "lines_needed": 999, "lines_available": 0}

        char_width = font_size_emu * AVG_CHAR_WIDTH_RATIO
        chars_per_line = max(1, int(usable_w / char_width))
        line_height = font_size_emu * LINE_HEIGHT_RATIO
        lines_available = max(1, int(usable_h / line_height))

        # Count lines needed (account for explicit newlines)
        lines_needed = 0
        for paragraph in text.split("\n"):
            if not paragraph:
                lines_needed += 1
            else:
                lines_needed += max(1, -(-len(paragraph) // chars_per_line))  # ceil division

        return {
            "fits": lines_needed <= lines_available,
            "lines_needed": lines_needed,
            "lines_available": lines_available,
            "chars_per_line": chars_per_line,
            "font_size_pt": round(font_size_emu / 12700, 1),
        }

    def _get_effective_font_size(self, text_frame) -> int:
        """Get the most common font size in a text frame (EMU)."""
        sizes = []
        for para in text_frame.paragraphs:
            for run in para.runs:
                if run.font.size:
                    sizes.append(int(run.font.size))
        if sizes:
            return max(set(sizes), key=sizes.count)  # most common
        return Pt(10)  # default fallback

    def _check_text_overflow(self, slide_idx, shape) -> list[Issue]:
        issues = []
        tf = shape.text_frame
        text = tf.text.strip()
        if not text:
            return issues

        font_size = self._get_effective_font_size(tf)
        box_w = shape.width or 0
        box_h = shape.height or 0

        if box_w <= 0 or box_h <= 0:
            return issues

        fit = self._estimate_text_fits(text, font_size, box_w, box_h)

        if not fit["fits"]:
            overflow_ratio = fit["lines_needed"] / max(1, fit["lines_available"])
            # Only flag if overflow exceeds threshold — minor wrapping is fine
            if overflow_ratio >= OVERFLOW_THRESHOLD:
                overflow_pct = (overflow_ratio - 1) * 100
                issues.append(Issue(
                    slide_index=slide_idx, shape_name=shape.name,
                    issue_type="text_overflow",
                    severity="critical" if overflow_pct > 80 else "warning",
                    description=(
                        f"Text needs ~{fit['lines_needed']} lines but box fits ~{fit['lines_available']} "
                        f"(font {fit['font_size_pt']}pt, {overflow_pct:.0f}% overflow)"
                    ),
                ))

        return issues

    def _check_and_fix_text_overflow(self, slide_idx, shape) -> list[Issue]:
        issues = self._check_text_overflow(slide_idx, shape)
        for issue in issues:
            if not issue.auto_fixable:
                continue

            tf = shape.text_frame
            font_size = self._get_effective_font_size(tf)
            box_w = shape.width or 0
            box_h = shape.height or 0
            text = tf.text

            # Only reduce font for SEVERE overflow (>2x capacity)
            # PowerPoint auto-wraps and auto-shrinks text — trust it for mild overflow
            fit = self._estimate_text_fits(text, font_size, box_w, box_h)
            overflow_ratio = fit["lines_needed"] / max(1, fit["lines_available"])

            if overflow_ratio < 2.0:
                # Mild overflow — let PowerPoint handle it
                issue.fix_applied = "Skipped (mild overflow, PowerPoint auto-wraps)"
                continue

            # Severe overflow — reduce font just one step (max 20% reduction)
            new_size = max(int(font_size * 0.8), MIN_FONT_EMU)
            if new_size < font_size:
                for para in tf.paragraphs:
                    for run in para.runs:
                        run.font.size = new_size
                issue.fix_applied = (
                    f"Reduced font from {font_size/12700:.1f}pt to {new_size/12700:.1f}pt"
                )

        return issues

    # -- Table checks --------------------------------------------------

    def _check_table(self, slide_idx, shape) -> list[Issue]:
        issues = []
        table = shape.table

        for ri, row in enumerate(table.rows):
            row_h = row.height or 0
            for ci, cell in enumerate(row.cells):
                col_w = table.columns[ci].width if ci < len(table.columns) else 0
                tf = cell.text_frame
                text = tf.text.strip()
                if not text:
                    continue

                font_size = self._get_effective_font_size(tf)

                # Check text overflow in cell — only flag significant overflow
                fit = self._estimate_text_fits(text, font_size, col_w, row_h)
                if not fit["fits"]:
                    overflow_ratio = fit["lines_needed"] / max(1, fit["lines_available"])
                    if overflow_ratio >= OVERFLOW_THRESHOLD:
                        issues.append(Issue(
                            slide_index=slide_idx, shape_name=f"{shape.name}[{ri},{ci}]",
                            issue_type="table_text_overflow",
                            severity="critical" if overflow_ratio > 2.0 else "warning",
                            description=(
                                f"Cell ({ri},{ci}) text needs ~{fit['lines_needed']} lines, "
                                f"fits ~{fit['lines_available']} at {fit['font_size_pt']}pt"
                            ),
                        ))

        # Flag entire empty trailing columns — PowerPoint may render these with
        # the template's tableStyle highlighting, making them look like a
        # populated "summary" column even though they're blank. LibreOffice
        # (used for the preview thumbnail) ignores tableStyle attributes, so
        # the preview looks fine but the downloaded PPTX doesn't match.
        n_cols = len(table.columns)
        for ci in range(n_cols - 1, -1, -1):  # scan from rightmost in
            col_empty = True
            for ri in range(len(table.rows)):
                if table.cell(ri, ci).text_frame.text.strip():
                    col_empty = False
                    break
            if not col_empty:
                break
            # This is a trailing empty column
            issues.append(Issue(
                slide_index=slide_idx, shape_name=f"{shape.name}[col={ci}]",
                issue_type="table_empty_column",
                severity="warning",
                description=(
                    f"Column {ci} of '{shape.name}' is entirely blank. "
                    f"PowerPoint may render it with the template's tableStyle "
                    f"highlight (different from the preview)."
                ),
                auto_fixable=False,
            ))

        return issues

    def _check_and_fix_table(self, slide_idx, shape) -> list[Issue]:
        issues = self._check_table(slide_idx, shape)
        table = shape.table

        for issue in issues:
            if not issue.auto_fixable:
                continue

            if issue.issue_type in ("font_too_large", "table_text_overflow"):
                # Parse cell coords from shape_name: "Table 5[1,2]"
                try:
                    coords = issue.shape_name.split("[")[1].rstrip("]").split(",")
                    ri, ci = int(coords[0]), int(coords[1])
                except (IndexError, ValueError):
                    continue

                cell = table.cell(ri, ci)
                tf = cell.text_frame
                font_size = self._get_effective_font_size(tf)
                col_w = table.columns[ci].width if ci < len(table.columns) else 0
                row_h = table.rows[ri].height or 0

                # Reduce font until it fits
                new_size = min(font_size, MAX_TABLE_FONT_EMU)
                text = tf.text
                while new_size > MIN_FONT_EMU:
                    fit = self._estimate_text_fits(text, new_size, col_w, row_h)
                    if fit["fits"]:
                        break
                    new_size = int(new_size * 0.85)

                if new_size < font_size:
                    new_size = max(new_size, MIN_FONT_EMU)
                    for para in tf.paragraphs:
                        for run in para.runs:
                            run.font.size = new_size
                    issue.fix_applied = f"Reduced to {new_size/12700:.1f}pt"

        return issues

    # -- Text overlap detection ----------------------------------------

    def _check_text_overlaps(self, slide_idx, slide) -> list[Issue]:
        """Detect text shapes that overlap vertically and both have content."""
        issues = []
        text_shapes = []
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                top = shape.top or 0
                bottom = top + (shape.height or 0)
                text_shapes.append({
                    "name": shape.name, "top": top, "bottom": bottom,
                    "left": shape.left or 0, "right": (shape.left or 0) + (shape.width or 0),
                    "text": shape.text_frame.text[:30],
                })

        # Check all pairs for overlap
        for i, a in enumerate(text_shapes):
            for b in text_shapes[i+1:]:
                # Check if they overlap vertically AND horizontally
                v_overlap = a["top"] < b["bottom"] and b["top"] < a["bottom"]
                h_overlap = a["left"] < b["right"] and b["left"] < a["right"]
                if v_overlap and h_overlap:
                    # Calculate overlap amount
                    overlap_emu = min(a["bottom"], b["bottom"]) - max(a["top"], b["top"])
                    overlap_in = overlap_emu / 914400
                    if overlap_in > 0.05:  # more than 0.05 inches overlap
                        issues.append(Issue(
                            slide_index=slide_idx,
                            shape_name=f"{a['name']} & {b['name']}",
                            issue_type="text_overlap",
                            severity="warning",
                            description=f"Text shapes overlap by {overlap_in:.2f}\": \"{a['text']}\" and \"{b['text']}\"",
                            auto_fixable=False,  # Complex to auto-fix — flag for user
                        ))
        return issues


def print_issues(issues: list[Issue]):
    """Pretty-print a list of issues."""
    if not issues:
        print("  No issues found.")
        return

    by_slide = {}
    for issue in issues:
        by_slide.setdefault(issue.slide_index, []).append(issue)

    for slide_idx in sorted(by_slide):
        print(f"\n  Slide {slide_idx + 1}:")
        for issue in by_slide[slide_idx]:
            icon = "!!" if issue.severity == "critical" else " !"
            fix = f" -> FIXED: {issue.fix_applied}" if issue.fix_applied else ""
            print(f"    [{icon}] {issue.issue_type}: {issue.shape_name}")
            print(f"         {issue.description}{fix}")
