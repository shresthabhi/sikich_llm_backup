"""Test script for template analyzer — verifies all placeholders are detected
including those inside Word text boxes / shapes."""

import sys
import re
sys.path.insert(0, ".")

from docx import Document
from lxml import etree

TEMPLATE_PATH = "Files/Templates/3 - LegalTech - Managed Services (Monthly) SOW Template (vJun2025)_BU.docx"
PLACEHOLDER_RE = re.compile(r"\{\{([^}]+)\}\}")


def scan_all_locations(doc_path: str) -> dict:
    """Scan every possible location in a DOCX for {{...}} placeholders."""
    doc = Document(doc_path)
    ns = {
        "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    }
    found = {}

    # 1. Paragraphs
    for i, p in enumerate(doc.paragraphs):
        for m in PLACEHOLDER_RE.finditer(p.text):
            found[m.group(1)] = f"paragraph[{i}]"

    # 2. Tables
    for ti, table in enumerate(doc.tables):
        for ri, row in enumerate(table.rows):
            for ci, cell in enumerate(row.cells):
                for p in cell.paragraphs:
                    for m in PLACEHOLDER_RE.finditer(p.text):
                        found[m.group(1)] = f"table[{ti}].row[{ri}].col[{ci}]"

    # 3. Headers / Footers
    for si, section in enumerate(doc.sections):
        for p in section.header.paragraphs:
            for m in PLACEHOLDER_RE.finditer(p.text):
                found[m.group(1)] = f"header[{si}]"
        for p in section.footer.paragraphs:
            for m in PLACEHOLDER_RE.finditer(p.text):
                found[m.group(1)] = f"footer[{si}]"

    # 4. Text boxes (shapes)
    xml_roots = [doc.element.body]
    for section in doc.sections:
        xml_roots.append(section.header._element)
        xml_roots.append(section.footer._element)

    for root in xml_roots:
        for idx, txbx in enumerate(root.findall(".//wps:txbx", ns)):
            text_nodes = txbx.findall(".//w:t", ns)
            content = "".join(t.text or "" for t in text_nodes)
            for m in PLACEHOLDER_RE.finditer(content):
                found[m.group(1)] = f"textbox[{idx}]"

    return found


def test_detection():
    """Test that all expected placeholders are found."""
    print("=" * 60)
    print("TEST: Placeholder Detection")
    print("=" * 60)

    found = scan_all_locations(TEMPLATE_PATH)

    print(f"\nDetected {len(found)} unique placeholder(s):\n")
    for i, (raw, loc) in enumerate(found.items(), 1):
        print(f"  {i:2d}. [{loc:25s}]  {raw[:80]}")

    # Expected placeholders (from manual inspection)
    expected = [
        # Cover page text boxes
        "First Name Last Name from Sikich Team",
        "PROFESSIONAL TITLE of above person",
        "Email id of above person - email@sikich.com",
        "CORE PRODUCT",
        "Service Date Range",
        "company name",
        "Month Day, 202Y",
        # Body paragraphs
        "SOW NUMBER",
        "Company Name",
        "SOW Effective Date",
        "SOWEndDate",
        "Renewal clause",  # partial match
        "Vendor",  # partial match
        "Enter vendor software name",  # partial match
        "$x,000",
        "[1-x]",
        "______ (XX)",
        "month/quarter",
        "$0.00",
        "$250",
        "[Drafter Note",  # partial match
    ]

    print("\n" + "-" * 60)
    print("CHECKING expected placeholders:\n")
    all_raw = list(found.keys())
    missing = []
    for exp in expected:
        matched = any(exp.lower() in raw.lower() for raw in all_raw)
        status = "PASS" if matched else "FAIL"
        if not matched:
            missing.append(exp)
        print(f"  [{status}] {exp}")

    print(f"\n{'=' * 60}")
    if missing:
        print(f"RESULT: FAIL — {len(missing)} placeholder(s) not found:")
        for m in missing:
            print(f"  - {m}")
    else:
        print(f"RESULT: PASS — All {len(expected)} expected placeholders detected")
    print(f"{'=' * 60}")
    return len(missing) == 0


def test_replacement():
    """Test that text replacement works across paragraphs and text boxes."""
    print("\n" + "=" * 60)
    print("TEST: Placeholder Replacement")
    print("=" * 60)

    doc = Document(TEMPLATE_PATH)
    ns = {
        "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
    }

    # Test replacements
    replacements = {
        "{{SOW NUMBER}}": "SOW-2026-001",
        "{{Company Name}}": "Acme Corporation",
        "{{SOW Effective Date}}": "January 1, 2026",
        "{{company name}}": "Acme Corporation",
        "{{First Name Last Name from Sikich Team}}": "Jane Smith",
        "{{PROFESSIONAL TITLE of above person}}": "Managing Director",
        "{{Email id of above person - email@sikich.com}}": "jane.smith@sikich.com",
        "{{CORE PRODUCT}}": "Litify",
        "{{Month Day, 202Y}}": "January 1, 2026",
    }

    # Replace in paragraphs
    for para in doc.paragraphs:
        full_text = "".join(run.text for run in para.runs)
        if "{{" not in full_text:
            continue
        new_text = full_text
        for ph, val in replacements.items():
            new_text = new_text.replace(ph, val)
        if new_text != full_text and para.runs:
            para.runs[0].text = new_text
            for run in para.runs[1:]:
                run.text = ""

    # Replace in text boxes
    xml_roots = [doc.element.body]
    for section in doc.sections:
        xml_roots.append(section.header._element)
        xml_roots.append(section.footer._element)

    for root in xml_roots:
        for txbx in root.findall(".//wps:txbx", ns):
            for w_p in txbx.findall(".//w:p", ns):
                t_nodes = w_p.findall(".//w:t", ns)
                if not t_nodes:
                    continue
                full_text = "".join(t.text or "" for t in t_nodes)
                if "{{" not in full_text:
                    continue
                new_text = full_text
                for ph, val in replacements.items():
                    new_text = new_text.replace(ph, val)
                if new_text != full_text:
                    t_nodes[0].text = new_text
                    for t in t_nodes[1:]:
                        t.text = ""

    # Save and verify
    output_path = "/tmp/test_template_replacement.docx"
    doc.save(output_path)

    # Reload and check
    doc2 = Document(output_path)
    checks = [
        ("SOW-2026-001 in paragraph", any("SOW-2026-001" in p.text for p in doc2.paragraphs)),
        ("Acme Corporation in paragraph", any("Acme Corporation" in p.text for p in doc2.paragraphs)),
        ("January 1, 2026 in paragraph", any("January 1, 2026" in p.text for p in doc2.paragraphs)),
    ]

    # Check text boxes in output
    for root in [doc2.element.body]:
        for txbx in root.findall(".//wps:txbx", ns):
            texts = txbx.findall(".//w:t", ns)
            content = "".join(t.text or "" for t in texts)
            if "Jane Smith" in content:
                checks.append(("Jane Smith in textbox", True))
            if "Managing Director" in content:
                checks.append(("Managing Director in textbox", True))
            if "jane.smith@sikich.com" in content:
                checks.append(("jane.smith@sikich.com in textbox", True))
            if "Litify" in content:
                checks.append(("Litify in textbox", True))

    # Verify no remaining {{ }} for the replaced vars
    remaining = scan_all_locations(output_path)
    replaced_raws = set()
    for ph in replacements:
        raw = ph[2:-2]  # strip {{ }}
        replaced_raws.add(raw)
    leftover = [r for r in remaining if r in replaced_raws]
    checks.append((f"No leftover for replaced vars (found {len(leftover)})", len(leftover) == 0))

    print()
    all_pass = True
    for label, ok in checks:
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_pass = False
        print(f"  [{status}] {label}")

    print(f"\n{'=' * 60}")
    print(f"RESULT: {'PASS' if all_pass else 'FAIL'}")
    print(f"Output saved to: {output_path}")
    print(f"{'=' * 60}")
    return all_pass


if __name__ == "__main__":
    ok1 = test_detection()
    ok2 = test_replacement()
    print(f"\n{'ALL TESTS PASSED' if ok1 and ok2 else 'SOME TESTS FAILED'}")
    sys.exit(0 if ok1 and ok2 else 1)
