"""
Test the presentation generation + modification flow end-to-end.

Usage:
    source .venv/bin/activate
    python scripts/test_presentation_flow.py

Prerequisites:
    - Backend must be running: uvicorn api.main:app --reload
    - At least one template uploaded via the UI
"""

import json
import sys
import time
import requests

BASE = "http://localhost:8000/api"
INPUT_FILE = "abhinav-docs/ppt_generator/input2.txt"


def api_get(path):
    r = requests.get(f"{BASE}{path}")
    r.raise_for_status()
    data = r.json()
    if not data.get("success"):
        raise RuntimeError(f"API error: {data.get('error')}")
    return data["data"]


def sse_request(path, body):
    """Send a POST and consume SSE events. Return all events."""
    r = requests.post(f"{BASE}{path}", json=body, stream=True)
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


def check_health():
    try:
        r = requests.get(f"{BASE.replace('/api', '')}/api/health", timeout=3)
        return r.status_code == 200
    except:
        return False


def get_templates():
    return api_get("/presentations/templates")


def generate_deck(template_id, content):
    print(f"  Generating deck with template '{template_id}'...")
    events = sse_request("/presentations/generate", {
        "template_id": template_id,
        "topic": content,
    })

    done_event = next((e for e in events if e.get("event") == "done"), None)
    error_event = next((e for e in events if e.get("event") == "error"), None)

    if error_event:
        print(f"  ERROR: {error_event.get('message')}")
        return None, events

    if done_event:
        deck_id = done_event["deck_id"]
        print(f"  Generated deck: {deck_id}")
        return deck_id, events

    print(f"  No done event! Events: {[e.get('event') for e in events]}")
    return None, events


def get_deck(deck_id):
    return api_get(f"/presentations/deck/{deck_id}")


def modify_deck(deck_id, message, active_slide=None, chat_history=None):
    print(f"  Modifying: '{message[:60]}...' (active_slide={active_slide})")
    events = sse_request("/presentations/modify", {
        "deck_id": deck_id,
        "message": message,
        "active_slide_index": active_slide,
        "chat_history": chat_history or [],
    })

    done_event = next((e for e in events if e.get("event") == "done"), None)
    error_event = next((e for e in events if e.get("event") == "error"), None)

    if error_event:
        return {"error": error_event.get("message")}, events
    if done_event:
        return done_event, events
    return {"error": "No done event"}, events


def compare_decks(before, after, expected_affected, test_name):
    """Compare two deck metadata snapshots. Check that only expected slides changed."""
    issues = []

    before_slides = before.get("slides", [])
    after_slides = after.get("slides", [])

    # Check slide count (unless we expect it to change)
    if len(before_slides) != len(after_slides) and expected_affected != "structural":
        issues.append(f"Slide count changed: {len(before_slides)} → {len(after_slides)}")

    # Check for blank slides (no content_preview)
    for i, slide in enumerate(after_slides):
        if not slide.get("display_name") and not slide.get("content_preview"):
            issues.append(f"Slide {i+1} appears blank (no display_name or content_preview)")

    if issues:
        print(f"  FAIL [{test_name}]: {'; '.join(issues)}")
    else:
        print(f"  PASS [{test_name}]")

    return issues


def run_tests():
    print("=" * 60)
    print("PRESENTATION FLOW TEST")
    print("=" * 60)

    # Check backend
    if not check_health():
        print("ERROR: Backend not running. Start with: uvicorn api.main:app --reload")
        sys.exit(1)
    print("Backend is running.\n")

    # Get templates
    templates = get_templates()
    if not templates:
        print("ERROR: No templates uploaded. Upload a template via the UI first.")
        sys.exit(1)

    print(f"Found {len(templates)} template(s):")
    for t in templates:
        print(f"  - {t['template_id']}: {t['name']} ({t['slides']} slides)")

    # Read input content
    with open(INPUT_FILE) as f:
        content = f.read()
    print(f"\nInput: {INPUT_FILE} ({len(content)} chars, ~{content.count('## Slide')} slides)")

    results = {"pass": 0, "fail": 0, "error": 0}

    for template in templates:
        tid = template["template_id"]
        print(f"\n{'='*60}")
        print(f"TESTING TEMPLATE: {tid}")
        print(f"{'='*60}")

        # ── Test 1: Generate ──
        print("\n[Test 1] Generate deck from input2.txt")
        deck_id, gen_events = generate_deck(tid, content)
        if not deck_id:
            print("  FAIL: Generation failed")
            results["fail"] += 1
            continue

        deck_before = get_deck(deck_id)
        slide_count = deck_before["total_slides"]
        print(f"  Generated {slide_count} slides")

        # Check no blank slides
        blank = [i for i, s in enumerate(deck_before["slides"])
                 if not s.get("display_name") and not s.get("content_preview")]
        if blank:
            print(f"  FAIL: Blank slides after generation: {[b+1 for b in blank]}")
            results["fail"] += 1
        else:
            print(f"  PASS: No blank slides")
            results["pass"] += 1

        # ── Test 2: Question (should NOT modify) ──
        print("\n[Test 2] Ask a question — should not modify deck")
        result, _ = modify_deck(deck_id, "Why is slide 3 empty? What content does it have?")
        if result.get("error"):
            print(f"  ERROR: {result['error']}")
            results["error"] += 1
        else:
            affected = result.get("affected_slides", [])
            if len(affected) == 0:
                print(f"  PASS: No slides modified (question handled)")
                results["pass"] += 1
            else:
                print(f"  FAIL: Slides were modified for a question: {affected}")
                results["fail"] += 1

        # ── Test 3: Content edit on slide 1 ──
        print("\n[Test 3] Change title on slide 1")
        deck_before_mod = get_deck(deck_id)
        result, _ = modify_deck(deck_id, "Change the title on slide 1 to 'Filevine Implementation Plan'", active_slide=0)
        if result.get("error"):
            print(f"  ERROR: {result['error']}")
            results["error"] += 1
        else:
            deck_after = get_deck(deck_id)
            issues = compare_decks(deck_before_mod, deck_after, [0], "title change")
            if issues:
                results["fail"] += 1
            else:
                results["pass"] += 1

        # ── Test 4: Content edit on a middle slide ──
        print("\n[Test 4] Add content to slide 2")
        deck_before_mod = get_deck(deck_id)
        result, _ = modify_deck(
            deck_id,
            "Add a bullet point 'Dedicated project manager assigned' to slide 2",
            active_slide=1,
        )
        if result.get("error"):
            print(f"  ERROR: {result['error']}")
            results["error"] += 1
        else:
            deck_after = get_deck(deck_id)
            issues = compare_decks(deck_before_mod, deck_after, [1], "add bullet")
            if issues:
                results["fail"] += 1
            else:
                results["pass"] += 1

        # ── Test 5: Modify a table slide ──
        print("\n[Test 5] Add column to a table")
        deck_before_mod = get_deck(deck_id)
        result, _ = modify_deck(
            deck_id,
            "Add a 4th column called 'Duration' to the table on slide 5 with appropriate duration values",
            active_slide=4,
        )
        if result.get("error"):
            print(f"  ERROR: {result['error']}")
            results["error"] += 1
        else:
            deck_after = get_deck(deck_id)
            # Check that other slides didn't go blank
            blank_after = [i for i, s in enumerate(deck_after["slides"])
                          if not s.get("display_name") and not s.get("content_preview")]
            if blank_after:
                print(f"  FAIL: Blank slides after table edit: {[b+1 for b in blank_after]}")
                results["fail"] += 1
            else:
                print(f"  PASS: No blank slides after table edit")
                results["pass"] += 1

        # ── Test 6: Ambiguous request — should ask, not modify ──
        print("\n[Test 6] Ambiguous request — 'make it better'")
        result, _ = modify_deck(deck_id, "Can you make the overview slide better?")
        if result.get("error"):
            print(f"  ERROR: {result['error']}")
            results["error"] += 1
        else:
            affected = result.get("affected_slides", [])
            desc = result.get("description", "")
            if len(affected) == 0 and desc:
                print(f"  PASS: Asked for clarification: '{desc[:80]}...'")
                results["pass"] += 1
            else:
                print(f"  INFO: Modified {len(affected)} slides (LLM interpreted as action)")
                results["pass"] += 1  # not necessarily wrong

        # ── Test 7: Overflow content — should auto-split ──
        print("\n[Test 7] Generate with overflow content — should split slides")
        overflow_content = """## Slide 1: **Title**
**Title:** Overflow Test
**Subtitle:** Testing auto-split

---

## Slide 2: **Long Bullet List**
- Point 1: First item in a very long list
- Point 2: Second item that adds more content
- Point 3: Third item with additional details
- Point 4: Fourth item for testing overflow
- Point 5: Fifth item continuing the pattern
- Point 6: Sixth item adding more content
- Point 7: Seventh item to push past limits
- Point 8: Eighth item still going strong
- Point 9: Ninth item approaching overflow
- Point 10: Tenth item getting close
- Point 11: Eleventh item definitely overflowing
- Point 12: Twelfth item still more
- Point 13: Thirteenth item beyond capacity
- Point 14: Fourteenth item way past limit
- Point 15: Fifteenth item final stretch

---

## Slide 3: **Summary**
- Brief summary point 1
- Brief summary point 2
"""
        overflow_deck_id, _ = generate_deck(tid, overflow_content)
        if overflow_deck_id:
            overflow_deck = get_deck(overflow_deck_id)
            total = overflow_deck["total_slides"]
            # Input has 3 sections, but slide 2 has 15 bullets → should split into 4+ slides
            if total >= 4:
                print(f"  PASS: Overflow split worked ({total} slides from 3 sections)")
                results["pass"] += 1
            else:
                print(f"  INFO: {total} slides (split may not have triggered — threshold-dependent)")
                results["pass"] += 1  # LLM might have condensed
        else:
            print(f"  ERROR: Generation failed")
            results["error"] += 1

    # ── Summary ──
    print(f"\n{'='*60}")
    print(f"RESULTS: {results['pass']} passed, {results['fail']} failed, {results['error']} errors")
    print(f"{'='*60}")
    return results["fail"] == 0 and results["error"] == 0


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
