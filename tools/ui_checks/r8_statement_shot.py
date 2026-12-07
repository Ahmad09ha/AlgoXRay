"""AX-R8-001: per line of the statement, report where it sits and whether the final period is
on the reading end. Also saves a screenshot.

Usage: python tools/ui_checks/r8_statement_shot.py code out.png [base_url]
"""
import json
import sys

from playwright.sync_api import sync_playwright

CODE, OUT = sys.argv[1], sys.argv[2]
BASE = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:8010"

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(BASE + "/v4/catalog", wait_until="networkidle")
    page.wait_for_timeout(500)
    page.fill("#problem-search", CODE)
    page.dispatch_event("#problem-search", "input")
    page.wait_for_timeout(600)
    page.locator("#problem-statement").screenshot(path=OUT)
    lines = page.evaluate("""() => {
        const p = document.getElementById('statement');
        const node = p.firstChild; const text = node.textContent; const box = p.getBoundingClientRect();
        const out = []; let start = 0;
        for (const line of text.split('\\n')) {
            const end = start + line.length;
            if (line.trim().length > 3 && out.length < 40) {
                const r = document.createRange(); r.setStart(node, start); r.setEnd(node, end);
                const rects = [...r.getClientRects()];
                const first = document.createRange(); first.setStart(node, start); first.setEnd(node, start + 1);
                const last = document.createRange(); last.setStart(node, end - 1); last.setEnd(node, end);
                const f = first.getBoundingClientRect(), l = last.getBoundingClientRect();
                out.push({text: line.slice(0, 40), left_gap: Math.round(r.getBoundingClientRect().left - box.left),
                          right_gap: Math.round(box.right - r.getBoundingClientRect().right),
                          reads: f.left < l.left ? 'ltr' : 'rtl'});
            }
            start = end + 1;
        }
        return out;
    }""")
    browser.close()
print(json.dumps(lines, ensure_ascii=False, indent=0))
