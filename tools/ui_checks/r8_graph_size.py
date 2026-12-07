"""AX-R8-002: size of every drawing offered after analysing a solution.

Usage: python tools/ui_checks/r8_graph_size.py code solution_file [out.png] [base_url]
"""
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

CODE, SOURCE = sys.argv[1], Path(sys.argv[2])
OUT = sys.argv[3] if len(sys.argv) > 3 else None
BASE = sys.argv[4] if len(sys.argv) > 4 else "http://127.0.0.1:8010"

MEASURE = """() => {
    const ids = ['diagram-graph', 'diagram-array', 'diagram-grid', 'input-diagram', 'path-graphs', 'graph-path-comparison', 'graph-walkthrough'];
    const out = {choice: document.getElementById('diagram-choice').value, viewport: innerHeight};
    for (const id of ids) {
        const e = document.getElementById(id);
        if (!e || !e.getClientRects().length) continue;
        const r = e.getBoundingClientRect();
        out[id] = Math.round(r.width) + 'x' + Math.round(r.height) + (e.getAttribute('viewBox') ? ' vb=' + e.getAttribute('viewBox') : '');
    }
    const svgs = [...document.querySelectorAll('#trace svg')].filter(s => s.getClientRects().length)
        .map(s => { const r = s.getBoundingClientRect(); return (s.id || s.getAttribute('class') || 'svg') + ':' + Math.round(r.width) + 'x' + Math.round(r.height); });
    out.svgs = svgs;
    const sc = document.querySelector('.story-rec-scroll');
    if (sc) out.rec_box = Math.round(sc.getBoundingClientRect().height) + ' scrollTop=' + Math.round(sc.scrollTop);
    out.nodes = document.querySelectorAll('#diagram-graph .graph-node').length;
    return out;
}"""

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(BASE + "/v4/catalog", wait_until="networkidle")
    page.wait_for_timeout(500)
    page.fill("#problem-search", CODE)
    page.dispatch_event("#problem-search", "input")
    page.wait_for_timeout(300)
    page.fill("#student-source", SOURCE.read_text(encoding="utf-8"))
    page.dispatch_event("#student-source", "input")
    stdin = os.environ.get("TRACE_STDIN")
    if stdin:
        page.evaluate("""s => { const d = document.getElementById('manual-input').closest('details');
            if (d) d.open = true; const f = document.getElementById('manual-input'); f.value = s;
            f.dispatchEvent(new Event('input')); }""", stdin.replace("\\n", "\n"))
        page.click("#trace-run")
    else:
        page.click("#analyze")
    page.wait_for_timeout(500)
    page.wait_for_function("() => !document.getElementById('analyze').disabled", timeout=240000)
    page.click("#tab-trace")
    page.wait_for_timeout(600)
    report = []
    options = page.eval_on_selector_all("#diagram-choice option", "os => os.map(o => o.value)")
    if not page.locator("#diagram-choice").is_visible():
        options = []
    for value in options or [None]:
        if value:
            page.select_option("#diagram-choice", value)
            page.wait_for_timeout(500)
        report.append(page.evaluate(MEASURE))
        if OUT and value:
            fig = page.locator("#input-diagram")
            if fig.is_visible():
                fig.screenshot(path=OUT.replace(".png", "_" + value + ".png"))
    browser.close()
print(json.dumps(report, ensure_ascii=False, indent=1))
