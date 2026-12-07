"""AX-R8-004: «وين صار الغلط؟» must land on the step where the wrong answer is printed.

Usage: python tools/ui_checks/r8_failure_check.py [base_url] code=file [code=file ...]
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8010"
CASES = [("149", "a149_bug.py"), ("893", "c893_bug.py"), ("2210", "b2210_bug.py"), ("938", "d938_bug.py")]
SOL = Path("D:/AlgoXRay-work/demo/sol")


def check(page, code, file):
    page.goto(BASE + "/v4/catalog", wait_until="networkidle")
    page.wait_for_timeout(500)
    page.fill("#problem-search", code)
    page.dispatch_event("#problem-search", "input")
    page.wait_for_timeout(300)
    page.fill("#student-source", (SOL / file).read_text(encoding="utf-8"))
    page.dispatch_event("#student-source", "input")
    page.click("#analyze")
    page.wait_for_timeout(500)
    page.wait_for_function("() => !document.getElementById('analyze').disabled", timeout=240000)
    page.wait_for_timeout(800)
    button = page.locator("button", has_text="وين صار الغلط")
    if not button.count():
        return {"verdict": page.inner_text("#verdict"), "button": False}
    button.first.click()
    page.wait_for_timeout(800)
    return page.evaluate("""() => {
        const note = document.getElementById('failure-focus');
        const step = document.getElementById('step');
        const story = document.querySelector('#code-story .story-counter');
        return {verdict: document.getElementById('verdict').textContent,
                trace_visible: !document.getElementById('trace').hidden,
                step: step.value + '/' + step.max,
                event: document.getElementById('event-label').textContent,
                story: story ? story.textContent : null,
                note: note ? note.textContent : null,
                note_top: note ? Math.round(note.getBoundingClientRect().top) : null};
    }""")


def main():
    out = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        for code, file in CASES:
            try:
                out[code] = check(page, code, file)
            except Exception as error:  # report and continue with the next case
                out[code] = {"error": str(error)[:300]}
        browser.close()
    Path("D:/AlgoXRay-work/ui_r8_failure.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written")


if __name__ == "__main__":
    main()
