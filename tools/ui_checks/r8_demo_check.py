"""Browser checks for the R8 demo fixes (AX-R8-003, AX-R8-007, ...).

Usage: python tools/ui_checks/r8_demo_check.py [base_url] [solution_dir]
Defaults: http://127.0.0.1:8010 and D:/AlgoXRay-work/demo/sol.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
SOL = Path(sys.argv[2] if len(sys.argv) > 2 else "D:/AlgoXRay-work/demo/sol")


def search(page, term):
    page.fill("#problem-search", term)
    page.dispatch_event("#problem-search", "input")
    page.wait_for_timeout(250)
    return page.evaluate("""() => ({
        count: document.getElementById('problem-count').textContent,
        options: [...document.getElementById('problem').options].filter(o => o.value).map(o => o.textContent),
        selected: document.getElementById('problem').value})""")


def picker_metrics(page):
    return page.evaluate("""() => {
        const box = id => { const e = document.getElementById(id); if (!e) return null;
            const r = e.getBoundingClientRect(); return Math.round(r.height); };
        const chips = [...document.querySelectorAll('#selected-tags li')].map(li => Math.round(li.getBoundingClientRect().height));
        const picker = document.querySelector('.catalog-input > .problem').getBoundingClientRect();
        const editor = document.getElementById('editor').getBoundingClientRect();
        return {search: box('problem-search'), tag: box('problem-tag'), chips,
                picker: Math.round(picker.height), editor: Math.round(editor.height)};
    }""")


def main():
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(BASE + "/v4/catalog", wait_until="networkidle")
        page.wait_for_timeout(800)
        for term in ["79", "149", "149a", "greedy", "rumor", "v3_2f30f3434433019dc79d", "1"]:
            results["search:" + term] = search(page, term)
        search(page, "2210")
        long_code = (SOL / "b2210_ok.py").read_text(encoding="utf-8")
        for label, code in [("short", "print(1)\n"), ("long", long_code), ("very_long", long_code * 3)]:
            page.fill("#student-source", code)
            page.dispatch_event("#student-source", "input")
            page.wait_for_timeout(200)
            results["layout:" + label] = picker_metrics(page)
        browser.close()
    print(json.dumps(results, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
