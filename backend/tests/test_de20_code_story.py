"""DE-20: the student's run told as code with values, structure, recursion and filling tables."""
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

from algoxray.paths import WEB
from algoxray.v4_code_story import code_story, show
from algoxray.v4_isolation import GUEST

SOURCE = """def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)

def add(acc, x):
    acc.append(x)
    return len(acc)

n = int(input())
dp = [0] * (n + 1)
dp[1] = 1
for i in range(2, n + 1):
    dp[i] = dp[i - 1] + dp[i - 2]
seen = []
total = 0
for v in range(3):
    if v % 2 == 0:
        total = add(seen, v)
    else:
        total += 10
print(fib(4), dp[n], total)
"""


def traced(source, stdin):
    out = json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", GUEST], input=json.dumps(
        {"source": source, "stdin": stdin, "seconds": 2, "trace_limit": 3000, "mode": "trace_profile"}).encode(), timeout=20))
    return out["events"]


@pytest.fixture(scope="module")
def story():
    return code_story(SOURCE, traced(SOURCE, "6\n"))


def test_each_line_records_what_it_changed_and_which_function_did_it(story):
    by_line = {}
    for s in story["steps"]:
        for c in s["changes"]:
            by_line.setdefault(s["line"], []).append(c)
    assert {"name": "n", "after": "6"} in by_line[10]
    assert by_line[14][-1]["after"] == "[0, 1, 1, 2, 3, 5, 8]"
    # total and seen change on line 19 inside add(): the change names the function.
    line19 = [c for c in by_line[19] if c["name"] == "total"]
    assert line19 and all(c["by"] == ["add"] for c in line19)
    assert any(s.get("returns") == "1" for s in story["steps"] if s["line"] == 3)


def test_structure_counts_loops_branches_and_calls(story):
    flat = []

    def walk(nodes):
        for n in nodes:
            flat.append(n)
            walk(n["children"])
    walk(story["structure"])
    by_label = {n["label"]: n for n in flat}
    assert by_label["for i in range(2, n + 1):"]["body_runs"] == 5
    branch = by_label["if v % 2 == 0:"]
    assert (branch["body_runs"], branch["else_runs"]) == (2, 1)
    assert by_label["def fib(n):"]["calls"] == 9 and by_label["def add(acc, x):"]["calls"] == 2
    # A step inside the second loop knows its iteration.
    assert any(p.get("iteration") == 3 for s in story["steps"] for p in s["path"])


def test_recursion_tree_holds_only_the_recursive_calls(story):
    rec = story["recursion"]
    assert rec["functions"] == ["fib"] and len(rec["calls"]) == 9
    root = next(c for c in rec["calls"] if c["parent"] is None)
    assert root["args"] == "n=4" and root["returned"] == "3"
    assert all(c["function"] == "fib" for c in rec["calls"])


def test_a_list_written_cell_by_cell_is_a_table(story):
    table = next(t for t in story["tables"] if t["name"] == "dp")
    assert table["rows"] == 1 and table["cols"] == 7 and table["writes"] >= 5
    assert table["snapshots"][-1]["values"] == [[0, 1, 1, 2, 3, 5, 8]]
    assert table["snapshots"][-1]["changed"] == [[0, 6]]


def test_no_story_without_events_and_values_are_short():
    assert code_story("print(1)", []) is None
    assert show({"kind": "list", "size": 100, "items": list(range(24)), "truncated": True}).endswith("(n=100)")
    assert len(show("x" * 500)) <= 48


def test_story_panel_renders_steps_comments_tree_recursion_and_table(story):
    playwright = pytest.importorskip("playwright.sync_api")
    data = {"status": "observed_mismatch", "student_source": SOURCE,
            "run_report": {"stop_reason": "witness_found", "physical_executions": 1, "elapsed_ms": 10},
            "witness": {"kind": "wrong_answer", "stdin": "6\n", "case": {}, "student": {"status": "ok", "stdout": "3 8 11"},
                        "reference": {"status": "ok", "stdout": "?"}, "trace": {"events": traced(SOURCE, "6\n"), "trace_status": "complete"}},
            "code_story": story}
    with playwright.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=True)
        except playwright.Error as exc:
            pytest.skip("Chromium executable unavailable: " + str(exc))
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))

            def route(request):
                path = urlparse(request.request.url).path
                if path.startswith("/static/") and (WEB / path.lstrip("/")).is_file():
                    request.fulfill(path=WEB / path.lstrip("/"))
                elif path == "/catalog-test":
                    request.fulfill(path=WEB / "v4-catalog.html", content_type="text/html")
                elif path.startswith("/api/"):
                    request.fulfill(status=200, content_type="application/json", body="[]")
                else:
                    request.fulfill(status=404, body="")
            page.route("**/*", route)
            page.goto("http://algoxray.test/catalog-test")
            page.wait_for_function("typeof window.CodeStory !== 'undefined' && typeof render === 'function'")
            page.evaluate("d => render(d, 'trace')", data)
            host = page.locator("#code-story")
            assert host.is_visible()
            assert host.locator(".story-line").count() == len(SOURCE.split("\n"))
            host.get_by_role("button", name="آخر خطوة").click()
            note = host.locator('.story-line[data-line="19"] .story-note').inner_text()
            assert "total = 2" in note and "add()" in note
            assert host.locator(".story-node.for").count() == 2
            assert host.locator(".story-recursion .rec-node").count() == 9
            assert host.locator(".story-recursion .rec-node.done").count() == 9
            assert host.locator(".story-tables td").count() >= 7
            # The raw event-by-event view stays available but folded.
            assert not page.locator("#raw-trace").evaluate("d => d.open")
            assert errors == []
        finally:
            browser.close()