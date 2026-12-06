"""R6: trace stepping keeps the page still (AX-R4-001), graph drawings keep the input's
direction and every vertex (AX-R3-006), and a cut trace or a list owned by another
frame is explained instead of shown as missing."""
import json
import re
import subprocess
import sys
from urllib.parse import urlparse

import pytest

from algoxray.paths import WEB
from algoxray.v4_catalog import student_analysis
from algoxray.v4_catalog_diagrams import input_diagram, sample_diagram, trace_tables
from algoxray.v4_code_story import code_story
from algoxray.v4_contracts import parse_stdin
from algoxray.v4_engine import analyze_package
from algoxray.v4_isolation import GUEST

import test_v4_default_graph_drawing as graphs
from test_v4_catalog import local_guest

STATIC = WEB / "static"

# A long program, so the code pane (max 520px) must scroll inside itself.
LONG = "\n".join(["n = int(input())", "total = 0"] + [f"x{i} = n + {i}" for i in range(60)] +
                 ["for i in range(n):", "    total += i", "print(total)"]) + "\n"

# A union-find over a module-level list; find() reads it as a global (510B shape).
UNION_FIND = """parent = list(range(6))
def find(x):
    while parent[x] != x:
        x = parent[x]
    return x
for a, b in [(0, 1), (1, 2), (3, 4), (2, 4)]:
    ra = find(a)
    rb = find(b)
    if ra != rb:
        parent[ra] = rb
print(find(0) == find(3))
"""


def traced(source, stdin, limit=3000):
    out = json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", GUEST], input=json.dumps(
        {"source": source, "stdin": stdin, "seconds": 2, "trace_limit": limit, "mode": "trace_profile"}).encode(), timeout=20))
    return out["events"], out["trace_status"]


def report(source, stdin, *, limit=3000, kind="wrong_answer", **extra):
    events, status = traced(source, stdin, limit)
    data = {"status": "observed_mismatch", "student_source": source,
            "run_report": {"stop_reason": "witness_found", "physical_executions": 1, "elapsed_ms": 10,
                           "parameters": {"trace_limit": limit}},
            "witness": {"kind": kind, "stdin": stdin, "case": {}, "student": {"status": "ok", "stdout": "0"},
                        "reference": {"status": "ok", "stdout": "1"}, "trace": {"events": events, "trace_status": status}},
            "trace_tables": trace_tables(events), "code_story": code_story(source, events)}
    data.update(extra)
    return data


@pytest.fixture(scope="module")
def page():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=True)
        except playwright.Error as exc:
            pytest.skip("Chromium executable unavailable: " + str(exc))
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.errors = []
            page.on("pageerror", lambda error: page.errors.append(str(error)))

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
            yield page
        finally:
            browser.close()


def show(page, data):
    page.evaluate("() => window.scrollTo(0, 0)")
    page.evaluate("d => render(d, 'trace')", data)
    page.evaluate("() => { document.getElementById('raw-trace').open = true; }")


# ---- AX-R4-001 ----------------------------------------------------------------

def test_stepping_code_does_not_scroll_the_window():
    story = (STATIC / "v4-code-story.js").read_text(encoding="utf-8")
    assert ".scrollIntoView(" not in story
    assert "pane.scrollTop" in story
    catalog = (STATIC / "v4-catalog.js").read_text(encoding="utf-8")
    for control in ("next-event", "previous-event", "step"):
        assert re.search(r'by\("' + control + r'"\)\.addEventListener\("(?:click|input)", \(\) => stepTo\(', catalog), control
    # The new current entry of the event path takes focus without scrolling the page.
    assert "querySelector('[aria-current=\"step\"]')?.focus({preventScroll: true})" in catalog


def test_next_keeps_the_page_still_while_the_code_pane_follows(page):
    show(page, report(LONG, "3\n"))
    story = page.locator("#code-story")
    assert story.is_visible()
    page.evaluate("() => document.getElementById('next-event').scrollIntoView({block: 'start'})")
    before = page.evaluate("() => window.scrollY")
    assert before > 0
    # The code story is above the screen: the old scrollIntoView() pulled the page up to it.
    assert page.evaluate("() => document.querySelector('#code-story .story-code').getBoundingClientRect().bottom") < 0
    counter = story.locator(".story-counter")
    seen = set()
    for _ in range(55):
        page.locator("#next-event").click()
        seen.add(counter.text_content())
        assert abs(page.evaluate("() => window.scrollY") - before) <= 1
    assert len(seen) > 40
    # The pane scrolled inside itself to keep the current line in view.
    pane = page.evaluate("""() => { const p = document.querySelector('#code-story .story-code');
        const r = p.querySelector('.current').getBoundingClientRect(), b = p.getBoundingClientRect();
        return {top: p.scrollTop, inside: r.top >= b.top - 1 && r.bottom <= b.bottom + 1}; }""")
    assert pane["top"] > 0 and pane["inside"]
    # Previous, the slider (keyboard) and the event path behave the same.
    page.locator("#previous-event").click()
    page.locator("#step").focus()
    page.keyboard.press("ArrowRight")
    page.locator("#event-path button").first.click()
    assert abs(page.evaluate("() => window.scrollY") - before) <= 1
    assert page.evaluate("() => document.activeElement.getAttribute('aria-current')") == "step"
    assert page.errors == []


# ---- trace truncation and missing snapshots --------------------------------------

def test_a_cut_trace_says_why_and_where_the_run_went_on(page):
    data = report(LONG, "40\n", limit=128)
    events = data["witness"]["trace"]["events"]
    assert data["witness"]["trace"]["trace_status"] == "truncated" and len(events) == 128
    show(page, data)
    note = page.locator("#trace-cut-note")
    assert note.is_visible()
    text = note.text_content()
    assert "128" in text and "ميزانيته الزمنية" in text and "الحكم مبني على خرج التشغيل الكامل" in text
    assert events[-1]["event_id"] in text and "السطر " + str(events[-1]["line"]) in text
    assert "سجل التشغيل مقتطع" in page.locator("#code-story").inner_text()
    page.evaluate("() => { document.getElementById('raw-trace').open = false; }")
    page.locator("#trace-cut-last").click()
    assert page.evaluate("() => document.getElementById('raw-trace').open")
    assert page.locator("#step").input_value() == "128"
    # An exception after the recorded part is placed by its line.
    failed = report(LONG, "40\n", limit=128, kind="exception")
    failed["witness"]["student"] = {"status": "exception", "failure_location": {"line": 65, "function": "<module>"}}
    show(page, failed)
    assert "الاستثناء وقع في السطر 65، بعد آخر حدث مسجّل" in note.text_content()
    # A complete trace shows no note.
    show(page, report(LONG, "3\n"))
    assert not note.is_visible() and not page.locator("#trace-cut-last").is_visible()
    assert "سجل التشغيل مقتطع" not in page.locator("#code-story").inner_text()
    assert page.errors == []


def test_a_list_of_the_caller_keeps_its_last_snapshot_inside_find(page):
    data = report(UNION_FIND, "")
    events = data["witness"]["trace"]["events"]
    tables = data["trace_tables"]
    assert [t["name"] for t in tables] == ["parent"] and tables[0]["function"] == "<module>"
    inside = next(i for i, e in enumerate(events) if e["function"] == "find" and e["kind"] == "line"
                  and any(x["function"] == "<module>" and "parent" in x["locals"] for x in events[:i]))
    show(page, data)
    page.select_option("#diagram-choice", "trace_table")
    page.evaluate("i => { const s = document.getElementById('step'); s.value = i + 1; s.dispatchEvent(new Event('input')); }", inside)
    caption = page.locator("#trace-table-caption").text_content()
    assert "لا توجد لقطة كاملة" not in caption
    assert "آخر لقطة لـ parent قبل هذه الخطوة" in caption and "find()" in caption
    assert page.locator("#trace-table-grid tbody td").count() == 6
    scope = page.locator("#locals-scope")
    assert scope.is_visible() and "find()" in scope.text_content()
    # Before the list exists the caption says it comes later, not that it is missing.
    page.evaluate("() => { const s = document.getElementById('step'); s.value = 1; s.dispatchEvent(new Event('input')); }")
    assert "لم يُرصد parent بعد" in page.locator("#trace-table-caption").text_content()
    assert not scope.is_visible()
    assert page.errors == []


# ---- AX-R3-006: graph drawings --------------------------------------------------

def test_every_server_graph_path_states_the_direction_from_the_manifest():
    pkg = graphs.package()
    case = parse_stdin(pkg["manifest"], "6 3\n1 2\n2 3\n1 3\n")
    drawn = input_diagram(pkg, {"case": case})
    # All six vertices, the isolated 4, 5 and 6 included, and every input edge.
    assert drawn["directed"] is False and drawn["vertices"] == [1, 2, 3, 4, 5, 6]
    assert drawn["edges"] == [[1, 2], [2, 3], [1, 3]]
    assert sample_diagram(pkg)["directed"] is False
    directed = graphs.package(graphs.manifest(fields=[*graphs.FIELDS[:2], {**graphs.FIELDS[2], "directed": True}]))
    assert input_diagram(directed, {"case": case})["directed"] is True
    # A correct solution (the 893C "no failure" page) is drawn from the full example input.
    correct = student_analysis(pkg, analyze_package(pkg, graphs.REFERENCE, case=case, reduce_calls=0, run=local_guest,
                                                    generator="catalog", capture_example=True))
    assert correct["status"] != "observed_mismatch"
    assert correct["diagram"]["directed"] is False
    assert correct["diagram"]["vertices"] == [1, 2, 3, 4, 5, 6] and correct["diagram"]["edges"] == [[1, 2], [2, 3], [1, 3]]


def graph_report(diagram):
    return {"status": "no_witness_found", "student_source": "print(0)\n",
            "run_report": {"stop_reason": "no_witness_found", "physical_executions": 1, "elapsed_ms": 1},
            "witness": {"kind": "match", "stdin": "", "case": {}, "student": {"status": "ok", "stdout": "0"},
                        "reference": {"status": "ok", "stdout": "0"}, "trace": {"events": [], "trace_status": "complete"}},
            "diagram": diagram}


def test_undirected_graphs_draw_every_vertex_and_edge_without_arrows(page):
    base = {"kind": "graph", "vertices": [1, 2, 3, 4, 5, 6], "edges": [[1, 2], [2, 3], [3, 1], [4, 5]],
            "trace": {}, "function": "<module>"}
    for flag, arrows in ((False, 0), (True, 4)):
        show(page, graph_report({**base, "directed": flag}))
        page.evaluate("() => selectTab('trace')")
        page.evaluate("() => { document.getElementById('raw-trace').open = true; }")
        assert page.locator("#input-diagram").is_visible()
        assert page.locator("#diagram-graph .graph-node").count() == 6
        assert page.locator("#diagram-graph .graph-edge").count() == 4
        assert page.locator("#diagram-graph .graph-edge[marker-end]").count() == arrows
    # An edge to an unknown vertex no longer aborts the drawing half way.
    show(page, graph_report({**base, "directed": False, "edges": [[1, 2], [2, 9], [4, 5]]}))
    page.evaluate("() => { document.getElementById('raw-trace').open = true; }")
    assert page.locator("#diagram-graph .graph-node").count() == 6
    assert page.locator("#diagram-graph .graph-edge").count() == 2
    assert "ضلعًا يشير إلى رأس خارج الرؤوس المرسومة" in page.locator("#diagram-edge-list").text_content()
    assert page.errors == []
