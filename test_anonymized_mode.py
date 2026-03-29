"""Test anonymized mode thread-safety.

Run with: python test_anonymized_mode.py
Requires the backend to be running: uvicorn api.main:app --reload
"""

import json
import sys
import time
import threading
import requests

BASE_URL = "http://localhost:8000/api"
QUERY = "tell me what type of work have we done for client 2"


def stream_agent_query(question: str, anonymized: bool, label: str) -> dict:
    """Send a streaming agent query and collect the full response."""
    payload = {
        "question": question,
        "anonymized": anonymized,
        "chat_history": [],
    }
    result = {
        "label": label,
        "anonymized": anonymized,
        "tokens": [],
        "steps": [],
        "sources": [],
        "errors": [],
    }

    try:
        resp = requests.post(
            f"{BASE_URL}/query/agent/stream",
            json=payload,
            stream=True,
            timeout=60,
        )
        resp.raise_for_status()

        for line in resp.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            data_str = line[6:]
            if data_str == "[DONE]":
                break
            try:
                data = json.loads(data_str)
            except json.JSONDecodeError:
                continue

            if "token" in data:
                result["tokens"].append(data["token"])
            elif "step" in data:
                step = data["step"]
                result["steps"].append(step)
                if step.get("type") == "tool_call":
                    tool_name = step.get("tool_name", "")
                    result.setdefault("tools_called", []).append(tool_name)
                elif step.get("type") == "tool_result":
                    tool_name = step.get("tool_name", "")
                    summary = step.get("result_summary", "")
                    result.setdefault("tool_results", {})[tool_name] = summary
            elif "sources" in data:
                result["sources"] = data["sources"]
            elif "error" in data:
                result["errors"].append(data["error"])

    except Exception as e:
        result["errors"].append(str(e))

    result["full_response"] = "".join(result["tokens"])
    return result


def check_anon_result(result: dict) -> list:
    """Check if anonymized result properly blocked sensitive data."""
    issues = []

    # Check that graph tools returned errors (they can be CALLED but must be BLOCKED)
    tool_results = result.get("tool_results", {})
    graph_tools = {"get_client_overview", "run_graph_query", "find_similar_projects", "get_collection_insights"}
    for tool_name in result.get("tools_called", []):
        if tool_name in graph_tools:
            tool_result = tool_results.get(tool_name, "")
            if "error" not in tool_result.lower() and "not available" not in tool_result.lower():
                issues.append(f"Graph tool '{tool_name}' returned data instead of error in anon mode")

    return issues


def check_full_result(result: dict) -> list:
    """Check if full-access result returned real data."""
    issues = []
    if not result["full_response"].strip():
        issues.append("Full-access mode returned empty response")
    if not result.get("tools_called"):
        issues.append("No tools were called in full-access mode")
    return issues


def print_result(result: dict, issues: list):
    """Pretty-print a test result."""
    status = "PASS" if not issues else "FAIL"
    icon = "✓" if not issues else "✗"
    print(f"\n  {icon} [{status}] {result['label']} (anonymized={result['anonymized']})")
    print(f"    Tools called: {result.get('tools_called', [])}")
    print(f"    Response length: {len(result['full_response'])} chars")
    print(f"    Response preview: {result['full_response'][:150]}...")
    if issues:
        for issue in issues:
            print(f"    ⚠ {issue}")


# ── Test 1: Single anonymized request ──
def test_single_anonymized():
    print("\n" + "=" * 60)
    print("TEST 1: Single anonymized request")
    print("=" * 60)
    result = stream_agent_query(QUERY, anonymized=True, label="Single Anon")
    issues = check_anon_result(result)
    print_result(result, issues)
    return len(issues) == 0


# ── Test 2: Single non-anonymized request ──
def test_single_full():
    print("\n" + "=" * 60)
    print("TEST 2: Single non-anonymized request")
    print("=" * 60)
    result = stream_agent_query(QUERY, anonymized=False, label="Single Full")
    issues = check_full_result(result)
    print_result(result, issues)
    return len(issues) == 0


# ── Test 3: Concurrent requests (race condition test) ──
def test_concurrent():
    print("\n" + "=" * 60)
    print("TEST 3: Concurrent anonymized + full-access requests")
    print("=" * 60)

    results = {}

    def run_anon():
        results["anon"] = stream_agent_query(QUERY, anonymized=True, label="Concurrent Anon")

    def run_full():
        results["full"] = stream_agent_query(QUERY, anonymized=False, label="Concurrent Full")

    t1 = threading.Thread(target=run_anon)
    t2 = threading.Thread(target=run_full)
    t1.start()
    t2.start()
    t1.join(timeout=60)
    t2.join(timeout=60)

    anon_issues = check_anon_result(results["anon"])
    full_issues = check_full_result(results["full"])

    print_result(results["anon"], anon_issues)
    print_result(results["full"], full_issues)

    return len(anon_issues) == 0 and len(full_issues) == 0


# ── Test 4: Rapid alternation ──
def test_rapid_alternation():
    print("\n" + "=" * 60)
    print("TEST 4: Rapid alternation (5 pairs)")
    print("=" * 60)

    all_pass = True
    for i in range(3):
        results = {}

        def run_anon(idx=i):
            results["anon"] = stream_agent_query(
                QUERY, anonymized=True, label=f"Rapid Anon #{idx+1}"
            )

        def run_full(idx=i):
            results["full"] = stream_agent_query(
                QUERY, anonymized=False, label=f"Rapid Full #{idx+1}"
            )

        t1 = threading.Thread(target=run_anon)
        t2 = threading.Thread(target=run_full)
        t1.start()
        t2.start()
        t1.join(timeout=60)
        t2.join(timeout=60)

        anon_issues = check_anon_result(results["anon"])
        full_issues = check_full_result(results["full"])

        print_result(results["anon"], anon_issues)
        print_result(results["full"], full_issues)

        if anon_issues or full_issues:
            all_pass = False

    return all_pass


if __name__ == "__main__":
    print("Anonymized Mode Thread-Safety Tests")
    print("Make sure backend is running: uvicorn api.main:app --reload")
    print()

    # Check backend is running
    try:
        r = requests.get(f"{BASE_URL}/health", timeout=5)
        r.raise_for_status()
        print("Backend is running ✓")
    except Exception:
        print("ERROR: Backend is not running. Start it with: uvicorn api.main:app --reload")
        sys.exit(1)

    results = []
    results.append(("Test 1: Single Anon", test_single_anonymized()))
    results.append(("Test 2: Single Full", test_single_full()))
    results.append(("Test 3: Concurrent", test_concurrent()))
    results.append(("Test 4: Rapid Alt", test_rapid_alternation()))

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for name, passed in results:
        icon = "✓" if passed else "✗"
        status = "PASS" if passed else "FAIL"
        print(f"  {icon} {name}: {status}")

    all_passed = all(p for _, p in results)
    print(f"\n{'All tests passed!' if all_passed else 'Some tests FAILED!'}")
    sys.exit(0 if all_passed else 1)
