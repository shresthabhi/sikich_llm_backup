"""Generate identical-content sample files in every supported text format.

One fictional "Vendor Onboarding Summary" containing every anonymization data
type (PERSON, ORG, EMAIL, PHONE, ADDRESS, DATE, FINANCIAL, PERCENTAGE + an ID
edge case and a compact military date) is written out as .txt, .md, .csv,
.docx, .xlsx, .pdf and .pptx so the benchmark can compare how each format's
text extraction affects detection recall on identical content.
"""

import os

_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_docs")
_STEM = "PK_Testing_AllTypes_VendorOnboarding"

# Ordered (label, value) field set — the single source of truth for content.
FIELDS = [
    ("Prepared by",          "Marcus Halloway"),
    ("Reviewed by",          "Elena Vasquez"),
    ("Vendor",               "Brightline Logistics Inc"),
    ("Client",               "Cedar Grove Capital LLC"),
    ("CRM Platform",         "Salesforce"),
    ("Contact email",        "m.halloway@brightlinelogistics.com"),
    ("Contact phone",        "+1 (415) 552-7834"),
    ("Office address",       "1200 Harbor View Dr, Suite 450, San Francisco, CA 94111"),
    ("Contract number",      "CTR-2025-0098"),
    ("Prepared date",        "March 3, 2025"),
    ("Effective date",       "09SEP25"),
    ("Renewal date",         "December 1, 2025"),
    ("Total contract value", "$128,500.00"),
    ("Monthly retainer",     "$4,250.00"),
    ("Discount applied",     "15%"),
    ("Late fee rate",        "7.5%"),
]

TITLE = "Vendor Onboarding Summary"
_LINES = [f"{label}: {value}" for label, value in FIELDS]


def _txt(path):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(TITLE + "\n\n" + "\n".join(_LINES) + "\n")


def _md(path):
    body = "\n".join(f"- **{label}:** {value}" for label, value in FIELDS)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"# {TITLE}\n\n{body}\n")


def _csv(path):
    import csv
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Field", "Value"])
        for label, value in FIELDS:
            w.writerow([label, value])


def _docx(path):
    import docx
    d = docx.Document()
    d.add_heading(TITLE, level=1)
    t = d.add_table(rows=0, cols=2)
    for label, value in FIELDS:
        cells = t.add_row().cells
        cells[0].text = label
        cells[1].text = value
    d.save(path)


def _xlsx(path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append(["Field", "Value"])
    for label, value in FIELDS:
        ws.append([label, value])
    wb.save(path)


def _pdf(path):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=letter)
    width, height = letter
    y = height - 72
    c.setFont("Helvetica-Bold", 16)
    c.drawString(72, y, TITLE)
    y -= 36
    c.setFont("Helvetica", 11)
    for label, value in FIELDS:
        c.drawString(72, y, f"{label}: {value}")
        y -= 20
    c.save()


def _pptx(path):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    prs = Presentation()
    blank = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank)
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(6.5))
    tf = box.text_frame
    tf.word_wrap = True
    tf.text = TITLE
    for label, value in FIELDS:
        p = tf.add_paragraph()
        p.text = f"{label}: {value}"
        p.font.size = Pt(14)
    prs.save(path)


def main():
    os.makedirs(_DIR, exist_ok=True)
    builders = {
        "txt": _txt, "md": _md, "csv": _csv, "docx": _docx,
        "xlsx": _xlsx, "pdf": _pdf, "pptx": _pptx,
    }
    for ext, fn in builders.items():
        out = os.path.join(_DIR, f"{_STEM}.{ext}")
        fn(out)
        print(f"wrote {out}")


if __name__ == "__main__":
    main()
