"""Optional real Chromium check of the correct walkthrough, student writes and hints."""
import os
from pathlib import Path
from urllib.parse import urlparse

import pytest

from algoxray.paths import WEB
from algoxray.v4_catalog import student_analysis
from algoxray.v4_contracts import parse_stdin
from algoxray.v4_engine import analyze_package
from test_v4_catalog import local_guest
import test_v4_graph_paths as single
import test_v4_graph_vector_paths as seeded

CASES = {
    "missed_update": (single, "3 3\n1 3 10\n1 2 1\n2 3 1\n", single.DEFECT),
    "underestimate": (seeded, seeded.INPUT, seeded.DEFECT),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_walkthrough_stepper_writes_and_progressive_hints(name):
    playwright = pytest.importorskip("playwright.sync_api")
    module, stdin, source = CASES[name]
    p = module.package()
    raw = analyze_package(p, source, case=parse_stdin(p["manifest"], stdin), reduce_calls=0,
                          run=local_guest, generator="catalog")
    report = student_analysis(p, raw)
    walk = report["diagram"]["walkthrough"]
    assert walk["divergence"]["kind"] == name
    with playwright.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=True)
        except playwright.Error as exc:
            pytest.skip("Chromium executable unavailable: " + str(exc))
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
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
            page.wait_for_function("typeof window.CatalogDiagrams !== 'undefined' && typeof render === 'function'")
            page.evaluate("data => render(data, 'trace')", report)
            host = page.locator("#graph-walkthrough")
            assert host.is_visible()
            # The comparison panel is unchanged: still one combined graph.
            assert page.locator("#graph-path-comparison svg.path-graph").count() == 1
            graph = host.locator("svg.walk-graph")
            assert graph.locator(".graph-node").count() == len(report["diagram"]["vertices"])
            assert graph.locator(".graph-edge").count() == len(report["diagram"]["edges"])
            steps = walk["reference_steps"]
            assert f"الخطوة 1 من {len(steps)}" in host.locator(".walk-counter").inner_text()
            assert "البداية" in host.locator(".walk-caption").inner_text()
            assert host.locator(".walk-scale").count() == (1 if name == "underestimate" else 0)
            host.get_by_role("button", name="آخر خطوة").click()
            final = steps[-1]["distances"]
            shown = graph.locator(".graph-distance").evaluate_all("els => els.map(e => e.textContent)")
            assert shown == [c if c is not None else "∞" for c in final]
            assert host.locator(".walk-divergence").inner_text() == ""
            host.get_by_role("button", name="اذهب لخطوة الاختلاف").click()
            warning = host.locator(".walk-divergence").inner_text()
            assert "⚠" in warning and str(walk["divergence"]["vertex"]) in warning
            if name == "missed_update":
                assert graph.locator(".graph-edge.walk-improved").count() == 1
            # Student writes: one row per recorded change; the divergent write is marked.
            rows = host.locator(".walk-table tbody tr")
            assert rows.count() == len(walk["student_writes"])
            assert host.locator(".walk-table tr.path-evidence-row").count() == 1
            assert host.locator(".walk-table tr.walk-focus").count() >= 1
            # Hints open one at a time.
            hints = host.locator(".graph-fix-hints li")
            assert hints.count() == 1
            while host.locator(".graph-next-hint").count():
                before = hints.count()
                host.locator(".graph-next-hint").click()
                hints = page.locator("#graph-walkthrough .graph-fix-hints li")
                assert hints.count() == before + 1
            assert hints.count() == len(walk["hints"])
            text = page.locator("#graph-walkthrough .graph-fix-hints").inner_text()
            last = walk["hints"][-1]
            if name == "missed_update":
                assert f"السطر {last['guard_line']}" in text and last["candidate"] in text
            else:
                assert last["used_weight"] in text and last["correct_weight"] in text
            location = next(h for h in walk["hints"] if h["kind"] == "location")
            page.locator("#graph-walkthrough").get_by_role("button", name=f"اذهب للسطر {location['line']}").click()
            step = int(page.locator("#step").input_value())
            assert report["witness"]["trace"]["events"][step - 1]["event_id"] == location["event_id"]
            screenshots = os.environ.get("ALGOXRAY_GRAPH_SCREENSHOTS")
            if screenshots:
                target = Path(screenshots)
                target.mkdir(parents=True, exist_ok=True)
                page.locator("#graph-walkthrough").get_by_role("button", name="اذهب لخطوة الاختلاف").click()
                page.locator("#graph-path-comparison").screenshot(path=target / f"walk-{name}-comparison.png")
                page.locator("#graph-walkthrough").screenshot(path=target / f"walk-{name}.png")
                page.set_viewport_size({"width": 390, "height": 844})
                page.locator("#graph-walkthrough").screenshot(path=target / f"walk-{name}-mobile.png")
            assert not errors, errors
        finally:
            browser.close()
