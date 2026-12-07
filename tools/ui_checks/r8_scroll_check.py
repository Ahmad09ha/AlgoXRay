"""AX-R8-006: after "analyze", the result must come into view.

Usage: python tools/ui_checks/r8_scroll_check.py [base_url] [code] [solution_file]
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
CODE = sys.argv[2] if len(sys.argv) > 2 else "149"
SOURCE = Path(sys.argv[3] if len(sys.argv) > 3 else "D:/AlgoXRay-work/demo/sol/a149_bug.py")


def where(page):
    return page.evaluate("""() => {
        const r = document.getElementById('results');
        const s = document.getElementById('result-summary');
        const top = e => e ? Math.round(e.getBoundingClientRect().top) : null;
        return {scrollY: Math.round(scrollY), results_top: top(r), summary_top: top(s),
                hidden: r ? r.hidden : null, active: document.activeElement && document.activeElement.id,
                viewport: innerHeight, doc: document.documentElement.scrollHeight};
    }""")


def run_once(page):
    page.click("#analyze")
    page.wait_for_timeout(500)
    page.wait_for_selector("#results:not([hidden])", timeout=180000)
    page.wait_for_function("() => !document.getElementById('analyze').disabled", timeout=180000)
    out = {"0": where(page)}
    page.wait_for_timeout(3000)
    out["3000"] = where(page)
    return out


def main():
    report = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width, height in ((1440, 900), (1366, 768), (1920, 1080)):
            page = browser.new_page(viewport={"width": width, "height": height})
            page.goto(BASE + "/v4/catalog", wait_until="networkidle")
            page.wait_for_timeout(600)
            page.fill("#problem-search", CODE)
            page.dispatch_event("#problem-search", "input")
            page.wait_for_timeout(300)
            page.fill("#student-source", SOURCE.read_text(encoding="utf-8"))
            page.dispatch_event("#student-source", "input")
            first = run_once(page)
            # Second run from where the student usually is: back at the editor.
            page.evaluate("() => document.getElementById('editor').scrollIntoView({block: 'start'})")
            page.wait_for_timeout(300)
            before = where(page)
            second = run_once(page)
            report[f"{width}x{height}"] = {"first": first, "before_second": before, "second": second}
            page.close()
        browser.close()
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
