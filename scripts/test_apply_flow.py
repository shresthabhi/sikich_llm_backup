"""
Test the preview → apply flow end-to-end.
Generates a deck from input2.txt, sends a modification, checks preview, applies, verifies content updates.

Usage:
    source .venv/bin/activate
    python -u scripts/test_apply_flow.py
"""

import json
import sys
import time
import requests
import tempfile
import os

BASE = "http://localhost:8000/api"
INPUT_FILE = "abhinav-docs/ppt_generator/input2.txt"


def sse_request(path, body, timeout=300):
    """Send POST, consume SSE, return all events."""
    r = requests.post(f"{BASE}{path}", json=body, stream=True, timeout=timeout)
    r.raise_for_status()
    events = []
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        data = line[6:]
        if data == "[DONE]":
            break
        try:
            events.append(json.loads(data))
        except json.JSONDecodeError:
            events.append({"raw": data[:200]})
    return events


def api_get(path):
    r = requests.get(f"{BASE}{path}", timeout=10)
    r.raise_for_status()
    data = r.json()
    if not data.get("success"):
        raise RuntimeError(f"API error: {data.get('error')}")
    return data["data"]


def download_and_analyze_deck(deck_id):
    """Download PPTX and extract shape content per slide."""
    from pptx import Presentation

    r = requests.get(f"{BASE}/presentations/deck/{deck_id}/download", allow_redirects=True, timeout=30)
    tmp = os.path.join(tempfile.gettempdir(), f"test_{deck_id}.pptx")
    with open(tmp, "wb") as f:
        f.write(r.content)

    prs = Presentation(tmp)
    slides_data = []

    for i, slide in enumerate(prs.slides):
        shapes = {}
        for shape in slide.shapes:
            content = ""
            if shape.has_text_frame:
                content = shape.text_frame.text[:200]
            if shape.has_table:
                t = shape.table
                rows = []
                for ri in range(min(len(t.rows), 3)):
                    row = [t.cell(ri, ci).text[:30] for ci in range(min(len(t.columns), 5))]
                    rows.append(row)
                content = f"TABLE {len(t.rows)}x{len(t.columns)} {rows}"
            if content:
                shapes[shape.name] = content
        slides_data.append({"index": i, "shapes": shapes})

    os.unlink(tmp)
    return slides_data


def run_test():
    print("=" * 60)
    print("TEST: Preview → Apply Flow")
    print("=" * 60)

    # Check backend
    try:
        r = requests.get(f"{BASE.replace('/api', '')}/api/health", timeout=3)
        if r.status_code != 200:
            raise Exception()
    except:
        print("ERROR: Backend not running")
        sys.exit(1)
    print("Backend is running.\n")

    # Get template
    templates = api_get("/presentations/templates")
    if not templates:
        print("ERROR: No templates. Upload one first.")
        sys.exit(1)

    tid = templates[0]["template_id"]
    print(f"Template: {tid}\n")

    # Read input
    with open(INPUT_FILE) as f:
        content = f.read()
    print(f"Input: {len(content)} chars\n")

    # ── Step 1: Generate deck ──
    print("[Step 1] Generating deck...")
    gen_events = sse_request("/presentations/generate", {
        "template_id": tid, "topic": content,
    })
    done = next((e for e in gen_events if e.get("event") == "done"), None)
    if not done:
        print("  FAIL: No done event")
        print(f"  Events: {[e.get('event') for e in gen_events]}")
        sys.exit(1)
    deck_id = done["deck_id"]
    print(f"  Generated: {deck_id}")

    # Analyze initial deck
    print("\n[Step 2] Analyzing initial deck...")
    initial_slides = download_and_analyze_deck(deck_id)
    print(f"  {len(initial_slides)} slides")
    for s in initial_slides:
        shape_names = list(s["shapes"].keys())
        first_content = list(s["shapes"].values())[0][:60] if s["shapes"] else "[empty]"
        print(f"  Slide {s['index']+1}: {len(shape_names)} shapes — {first_content}")

    # ── Step 3: Send a modification (should get preview) ──
    print("\n[Step 3] Sending modification: 'Change the title on slide 1 to Test Title'")
    mod_events = sse_request("/presentations/modify", {
        "deck_id": deck_id,
        "message": "Change the title on slide 1 to 'Test Title for Filevine'",
        "active_slide_index": 0,
        "chat_history": [],
    })

    done = next((e for e in mod_events if e.get("event") == "done"), None)
    if not done:
        print("  FAIL: No done event")
        print(f"  Events: {[e.get('event') for e in mod_events]}")
        sys.exit(1)

    is_preview = done.get("is_preview", False)
    steps = done.get("steps", [])
    affected = done.get("affected_slides", [])
    desc = done.get("description", "")
    print(f"  is_preview={is_preview}, steps={len(steps)}, affected={affected}")
    print(f"  description: {desc[:100]}")

    if is_preview:
        print(f"\n  Preview steps:")
        for step in steps:
            print(f"    Step {step.get('step_index', '?')}: {step.get('label', '?')}")
            print(f"      {step.get('detail', '')[:100]}")

        # ── Step 4: Apply the preview ──
        print(f"\n[Step 4] Applying preview via /modify/apply...")
        apply_events = sse_request("/presentations/modify/apply", {
            "deck_id": deck_id,
        })
        apply_done = next((e for e in apply_events if e.get("event") == "done"), None)
        if not apply_done:
            err = next((e for e in apply_events if e.get("event") == "error"), None)
            print(f"  FAIL: No done event")
            if err:
                print(f"  Error: {err.get('message')}")
            print(f"  Events: {[e.get('event') for e in apply_events]}")
            sys.exit(1)

        print(f"  Applied! affected_slides={apply_done.get('affected_slides', [])}")
    else:
        print(f"\n  Modification applied directly (no preview step)")
        print(f"  affected_slides={affected}")

    # ── Step 5: Verify content changed ──
    print(f"\n[Step 5] Analyzing deck after modification...")
    modified_slides = download_and_analyze_deck(deck_id)

    # Check slide 1 title changed
    slide1_before = initial_slides[0]["shapes"] if initial_slides else {}
    slide1_after = modified_slides[0]["shapes"] if modified_slides else {}

    print(f"\n  Slide 1 comparison:")
    for name in set(list(slide1_before.keys()) + list(slide1_after.keys())):
        before = slide1_before.get(name, "[missing]")[:60]
        after = slide1_after.get(name, "[missing]")[:60]
        changed = "CHANGED" if before != after else "same"
        print(f"    [{name}] {changed}")
        if changed == "CHANGED":
            print(f"      before: {before}")
            print(f"      after:  {after}")

    # Check other slides NOT changed
    print(f"\n  Other slides unchanged check:")
    all_same = True
    for i in range(1, min(len(initial_slides), len(modified_slides))):
        before_shapes = initial_slides[i]["shapes"]
        after_shapes = modified_slides[i]["shapes"]
        # Compare content
        diff = False
        for name in set(list(before_shapes.keys()) + list(after_shapes.keys())):
            if before_shapes.get(name, "") != after_shapes.get(name, ""):
                diff = True
                break
        status = "CHANGED" if diff else "same"
        if diff:
            all_same = False
            print(f"    Slide {i+1}: {status} (unexpected!)")
        else:
            print(f"    Slide {i+1}: {status}")

    # ── Step 6: Check deck_state ──
    print(f"\n[Step 6] Checking deck_state...")
    # We can't directly access deck_state via API, but we can check metadata
    deck_meta = api_get(f"/presentations/deck/{deck_id}")
    print(f"  Deck metadata: {deck_meta['total_slides']} slides")
    pending_check = "pending_modifications" not in str(deck_meta)
    print(f"  Pending cleared: {pending_check}")

    # ── Summary ──
    title_changed = any(
        "Test Title" in v or "Filevine" in v
        for v in modified_slides[0]["shapes"].values()
    ) if modified_slides else False

    print(f"\n{'='*60}")
    print(f"RESULTS:")
    print(f"  Title changed on slide 1: {'PASS' if title_changed else 'FAIL'}")
    print(f"  Other slides unchanged:   {'PASS' if all_same else 'FAIL'}")
    print(f"  Slide count preserved:    {'PASS' if len(initial_slides) == len(modified_slides) else 'FAIL'}")
    print(f"{'='*60}")

    return title_changed and all_same


if __name__ == "__main__":
    success = run_test()
    sys.exit(0 if success else 1)
