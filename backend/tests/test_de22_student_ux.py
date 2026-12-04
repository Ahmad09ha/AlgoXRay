"""DE-22: catalog page guidance for students: steps, plain summary, trace jump bar."""
from urllib.parse import urlparse

import pytest

from algoxray.paths import WEB

SOURCE = "n = int(input())\nprint(n + 1)\n"


def report(status, **extra):
    base = {"status": status, "student_source": SOURCE,
            "run_report": {"stop_reason": "witness_found", "physical_executions": 3, "elapsed_ms": 10},
            "search": {"unique_executed": 9, "duplicate": 0, "rejected_invalid": 0,
                       "levels": {"published": 2, "minimum": 1, "maximum": 1, "near_limits": 1, "middle": 1, "varied": 3}}}
    base.update(extra)
    return base


WRONG = report("observed_mismatch", witness={
    "kind": "wrong_answer", "stdin": "3\n", "case": {"n": 3},
    "student": {"status": "ok", "stdout": "4"}, "reference": {"status": "ok", "stdout": "5"},
    "judgment": {"status": "rejected"}, "trace": {"events": [], "trace_status": "complete"}},
    learning_hints=[{"level": 1, "text": "حالة الفشل"}, {"level": 3, "text": "راجع السطر 2: الإضافة."}])
CRASH = report("observed_mismatch", witness={
    "kind": "exception", "stdin": "0\n", "case": {"n": 0},
    "student": {"status": "exception", "detail": "ZeroDivisionError", "stdout": ""},
    "reference": {"status": "ok", "stdout": "1"}, "trace": {"events": [], "trace_status": "complete"}})
PASSED = report("no_witness_found", witness=None)


@pytest.fixture(scope="module")
def page():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(headless=True)
        except playwright.Error as exc:
            pytest.skip("Chromium executable unavailable: " + str(exc))
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 1000})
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
            page.wait_for_function("typeof window.StudentUX !== 'undefined' && typeof render === 'function'")
            yield page
        finally:
            browser.close()


def test_three_steps_follow_what_the_student_has_done(page):
    steps = page.locator("#ux-steps li")
    assert steps.count() == 3
    assert steps.nth(0).get_attribute("data-state") == "current"
    page.locator("#student-source").fill(SOURCE)
    page.evaluate("StudentUX.updateSteps()")
    assert steps.nth(1).get_attribute("data-state") == "done"
    assert steps.nth(0).get_attribute("aria-current") == "step"


def test_wrong_answer_summary_shows_case_and_next_step_and_buttons_open_tabs(page):
    page.evaluate("d => render(d, 'search')", WRONG)
    summary = page.locator("#result-summary")
    assert summary.is_visible() and summary.get_attribute("data-tone") == "warning"
    assert "جواب غلط" in summary.locator(".ux-summary-title").inner_text()
    boxes = summary.locator(".ux-summary-box pre")
    assert [boxes.nth(i).inner_text() for i in range(3)] == ["3", "5", "4"]
    assert "راجع السطر 2" in summary.locator(".ux-summary-next").inner_text()
    summary.get_by_role("button", name="التلميحات").click()
    assert page.locator("#hints").is_visible()
    summary.get_by_role("button", name="\u0639\u062f\u0651\u0644 \u0627\u0644\u0643\u0648\u062f \u0648\u062d\u0644\u0651\u0644 \u0645\u0646 \u062c\u062f\u064a\u062f").click()
    # AX-R2-004: no re-verify button or tab; the student analyses the corrected code again.
    assert summary.get_by_role("button", name="صلّحت؟ تحقّق من التصحيح").count() == 0
    assert page.locator("#tab-repair, #repair").count() == 0
    assert page.locator("#student-source").evaluate("(element) => document.activeElement === element")
    assert page.locator("#ux-steps li").nth(2).get_attribute("data-state") == "done"


def test_crash_and_pass_have_their_own_plain_words(page):
    page.evaluate("d => render(d, 'search')", CRASH)
    summary = page.locator("#result-summary")
    assert "وقف بخطأ" in summary.inner_text() and "ZeroDivisionError" in summary.inner_text()
    page.evaluate("d => render(d, 'search')", PASSED)
    assert summary.get_attribute("data-tone") == "positive"
    text = summary.inner_text()
    assert "ما لقينا غلط" in text and "9 اختبار" in text and "مش برهان" in text
    assert summary.locator(".ux-summary-grid").count() == 0
    summary.get_by_role("button", name="جرّب مدخل من عندك").click()
    assert page.locator("#specific-input").evaluate("d => d.open")


def test_hint_model_choice_is_folded_into_optional_settings(page):
    settings = page.locator("details.catalog-settings")
    assert settings.count() == 1 and not settings.evaluate("d => d.open")
    assert settings.locator("#hint-model").count() == 1


def test_mobile_layout_stacks_steps_and_summary(page):
    page.set_viewport_size({"width": 390, "height": 900})
    page.evaluate("d => render(d, 'search')", WRONG)
    widths = page.evaluate("""() => [...document.querySelectorAll('.ux-summary-box')].map(b => b.getBoundingClientRect().width)""")
    assert all(w > 250 for w in widths)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    page.set_viewport_size({"width": 1280, "height": 1000})
    assert page.errors == []


def test_problem_list_is_open_on_first_load(page):
    page.evaluate("""problems = [1, 2, 3].map(i => ({id: 'p' + i, code: 'P' + i, title: 'Problem ' + i, tags: [], statement: ''}));
                     document.getElementById('problem-search').value = ''; filterProblems('', false);""")
    select = page.locator("#problem")
    assert select.evaluate("el => el.size") == 3
    assert select.locator("option:not([hidden])").count() == 3


def test_next_step_follows_the_verified_repair_when_it_arrives(page):
    # The summary is drawn before the repair search ends; it must not keep pointing elsewhere.
    page.evaluate("d => render(d, 'search')", WRONG)
    page.evaluate("""d => StudentUX.refreshNext({...d, ai: {learning_hints: [
        {level: 1, text: "first"},
        {level: 3, text: "\u0631\u0627\u062c\u0639 \u0627\u0644\u0633\u0637\u0631 12: if cats >= m:", line: 12},
        {level: 4, text: "verified", authority: "witness_verified", line: 12}]}})""", WRONG)
    text = page.locator("#result-summary .ux-summary-next").inner_text()
    assert "\u0627\u0644\u0633\u0637\u0631 12" in text and "if cats >= m" in text
