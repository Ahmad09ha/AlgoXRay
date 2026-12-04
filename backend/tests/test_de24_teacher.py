"""DE-24: guided teacher page. The browser drives the real page against a mocked API."""
import json
from urllib.parse import urlparse

import pytest

from algoxray.paths import WEB

STATEMENT = "Watermelon\nInput\nThe first line contains w (1 ≤ w ≤ 100).\nOutput\nPrint YES or NO."
MANIFEST = {"id": "cf_4a", "title": "Watermelon", "statement": STATEMENT, "schema_version": 2,
            "fields": [{"name": "w", "kind": "int", "min": 1, "max": 100}], "lines": [["w"]], "output": "tokens"}
MULTI = {**MANIFEST, "repeat": {"min": 1, "max": 100}}
COMPLETED = {"job_id": "b" * 32, "status": "completed", "tests": 14, "core": 6, "elapsed_seconds": 42,
             "package_key": "a" * 64, "artifact_key": "c" * 64,
             "quality": {"confirmed_wrong_answer_mutants": 4, "context_selection": {"status": "completed", "picks": [{}, {}]}},
             "readiness": {"blocking": [], "limitations": ["single_reference"]}}


def api_reply(path, body, options):
    if path == "/api/v4/packages/intake" and options.get("multi"):
        return {"statement": STATEMENT, "samples": [{"stdin": "2\n8\n3\n", "stdout": "YES\nNO"}], "tags": [],
                "intake": {"kind": "codeforces"}, "formula_count": 0, "warning": ""}
    if path == "/api/session":
        return {"custom_code_token": "tok", "max_source_bytes": 32768}
    if path == "/api/v4/packages/intake":
        return {"statement": STATEMENT, "samples": [{"stdin": "8\n", "stdout": "YES"}], "tags": ["math", "brute force"],
                "intake": {"kind": "codeforces"}, "formula_count": 0, "warning": ""}
    if path == "/api/v4/problem-engine/draft" and options.get("multi"):
        return {"manifest": MULTI, "provenance": {"unresolved": []}, "compiler": {"blockers": []}}
    if path == "/api/v4/packages/draft/preflight" and options.get("multi"):
        return {"status": "draft_structure", "sample_issues": [],
                "controls": [{"case": {"cases": [{"w": int(x)} for x in row["stdin"].split()[1:]]}, "expected": row["expected"],
                              "origin": row["origin"]} for row in body["raw_controls"]]}
    if path == "/api/v4/problem-engine/draft":
        return {"manifest": MANIFEST, "provenance": {"unresolved": []}, "compiler": {"blockers": options.get("blockers", [])}}
    if path == "/api/v4/catalog":
        return [{"id": "cf_4a", "version": 2, "key": "d" * 64, "title": "Watermelon"}]
    if path == "/api/v4/packages/draft/preflight":
        return {"status": "draft_structure", "sample_issues": [],
                "controls": [{"case": {"w": int(row["stdin"])}, "expected": row["expected"], "origin": row["origin"]}
                             for row in body["raw_controls"]]}
    if path == "/api/v4/packages/approve":
        return {"status": "rejected", "review": {"passed": False, "checks": [
            {"case": {"w": 8}, "status": "ok", "matches": True},
            {"case": {"w": 3}, "status": "exception", "matches": False}]}} if options.get("reject") else \
            {"status": "approved_by_owner", "key": "a" * 64, "review": {"passed": True}}
    if path == "/api/v4/preparation/start":
        return {**COMPLETED, "status": "running", "phase": "adaptive_search", "tests": 3, "quality": None, "elapsed_seconds": 5}
    if path == "/api/v4/preparation/status":
        return COMPLETED
    if path == "/api/v4/preparation/publish":
        return {"status": "published", "prepared_tests": 14, "prepared_key": "c" * 64}
    return None


@pytest.fixture
def browser():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as pw:
        try:
            chromium = pw.chromium.launch(headless=True)
        except playwright.Error as exc:
            pytest.skip("Chromium executable unavailable: " + str(exc))
        try:
            yield chromium
        finally:
            chromium.close()


def open_page(browser, width=1280, **options):
    page = browser.new_page(viewport={"width": width, "height": 1000})
    page.errors, page.calls = [], []
    page.on("pageerror", lambda error: page.errors.append(str(error)))

    def route(request):
        path = urlparse(request.request.url).path
        if path.startswith("/static/") and (WEB / path.lstrip("/")).is_file():
            request.fulfill(path=WEB / path.lstrip("/"))
        elif path == "/teacher-test":
            request.fulfill(path=WEB / "v4-teacher.html", content_type="text/html")
        elif path.startswith("/api/"):
            raw = request.request.post_data
            body = json.loads(raw) if raw else None
            page.calls.append((path, body, request.request.headers.get("x-algoxray-token")))
            reply = api_reply(path, body, options)
            request.fulfill(status=200 if reply is not None else 404, content_type="application/json",
                            body=json.dumps(reply if reply is not None else {"detail": "not mocked"}))
        else:
            request.fulfill(status=404, body="")
    page.route("**/*", route)
    page.goto("http://algoxray.test/teacher-test")
    page.wait_for_function("typeof window.TeacherWizard !== 'undefined' && TeacherWizard.state.token === 'tok'")
    return page


def calls(page, path):
    return [body for p, body, _ in page.calls if p == path]


def reach_step_three(page):
    page.fill("#problem-url", "https://codeforces.com/problemset/problem/4/A")
    page.click("#import-button")
    page.wait_for_selector("#problem-preview:not([hidden])")
    page.click("#to-step-2")
    page.click("#draft-button")
    page.wait_for_selector("#draft-result:not([hidden])")
    page.wait_for_function("TeacherWizard.state.version > 1")
    page.click("#to-step-3")


def test_full_journey_from_link_to_published(browser):
    page = open_page(browser)
    steps = page.locator("#teacher-steps li")
    assert steps.nth(0).get_attribute("aria-current") == "step"
    reach_step_three(page)
    assert "عدد صحيح" in page.inner_text("#field-rows") and "1 … 100" in page.inner_text("#field-rows")
    assert page.get_attribute("#published-note", "hidden") is None and "3" in page.text_content("#published-note")
    assert steps.nth(2).get_attribute("aria-current") == "step"
    tests = page.locator(".teacher-test")
    assert tests.count() == 2 and tests.nth(0).locator(".test-stdin").input_value() == "8\n"
    page.fill("#reference", "w=int(input())\nprint('YES' if w>2 and w%2==0 else 'NO')\n")
    tests.nth(1).locator(".test-stdin").fill("3")
    tests.nth(1).locator(".test-expected").fill("NO")
    page.click("#to-step-4")
    page.wait_for_selector("#step-4:not([hidden])")
    raw = calls(page, "/api/v4/packages/draft/preflight")[0]["raw_controls"]
    assert [(r["stdin"], r["expected"], r["origin"]) for r in raw] == [("8\n", "YES", "published"), ("3\n", "NO", "owner_reviewed")]

    prepare = page.locator("#prepare-button")
    assert prepare.is_disabled()
    page.fill("#reference-origin", "my accepted solution")
    assert prepare.is_disabled()  # still needs the explicit review
    page.check("#owner-reviewed")
    assert prepare.is_enabled()
    prepare.click()
    page.wait_for_selector("#quality:not([hidden])", timeout=8000)
    approve = calls(page, "/api/v4/packages/approve")[0]
    assert approve["owner_reviewed"] is True
    assert approve["package"]["catalog"]["version"] == 3 and approve["package"]["catalog"]["tags"] == ["math", "brute force"]
    assert len(approve["package"]["controls"]) == 2
    assert "14" in page.inner_text("#quality-list") and "2" in page.inner_text("#quality-list")

    publish = page.locator("#publish-button")
    assert publish.is_disabled()
    page.check("#quality-reviewed")
    publish.click()
    page.wait_for_selector("#published:not([hidden])")
    assert "14" in page.inner_text("#published-message")
    assert calls(page, "/api/v4/preparation/publish")[0] == {"job_id": "b" * 32, "owner_reviewed": True}
    assert all(token == "tok" for path, body, token in page.calls if body is not None)
    assert not page.errors


def test_blockers_stop_the_teacher_at_step_two(browser):
    # AX-R2-002: unresolved constraints keep the teacher on step 2 instead of being carried forward.
    page = open_page(browser, blockers=["sum of n over all test cases"])
    page.fill("#problem-url", "https://codeforces.com/problemset/problem/4/A")
    page.click("#import-button")
    page.wait_for_selector("#problem-preview:not([hidden])")
    page.click("#to-step-2")
    page.click("#draft-button")
    page.wait_for_selector("#draft-result:not([hidden])")
    assert page.locator("#blockers").is_visible() and "sum of n" in page.inner_text("#blocker-list")
    assert page.locator("#to-step-3").is_disabled()
    assert page.locator("#step-3").is_hidden()
    assert not page.errors


def test_rejected_reference_is_reported(browser):
    page = open_page(browser, reject=True)
    reach_step_three(page)
    page.fill("#reference", "print('YES')\n")
    page.locator(".teacher-test").nth(1).locator(".test-stdin").fill("3")
    page.locator(".teacher-test").nth(1).locator(".test-expected").fill("NO")
    page.click("#to-step-4")
    page.fill("#reference-origin", "x")
    page.check("#owner-reviewed")
    page.click("#prepare-button")
    page.wait_for_selector("#teacher-status[data-tone='warning']")
    assert "الحل المرجعي" in page.inner_text("#teacher-status")
    assert page.locator("#review-box").is_visible()
    items = page.locator("#review-list li")
    assert items.count() == 2 and items.nth(0).get_attribute("data-tone") == "positive"
    assert "توقف بخطأ" in items.nth(1).inner_text() and '{"w":3}' in items.nth(1).inner_text()
    assert "شكل المدخلات" in page.inner_text("#review-hints")
    assert not calls(page, "/api/v4/preparation/start")
    assert not page.errors


def test_one_test_is_not_enough(browser):
    page = open_page(browser)
    reach_step_three(page)
    page.fill("#reference", "print(1)\n")
    page.click("#to-step-4")
    page.wait_for_selector("#teacher-status[data-tone='warning']")
    assert page.locator("#step-3").is_visible()
    # AX-002: one single-case input is checked by the server and still refused.
    assert "حالتين أو أكثر" in page.inner_text("#teacher-status")


def test_one_multi_case_example_is_enough(browser):
    page = open_page(browser, multi=True)
    reach_step_three(page)
    assert page.locator(".teacher-test").count() == 1
    page.fill("#reference", "for _ in range(int(input())):\n    w=int(input())\n    print('YES' if w>2 and w%2==0 else 'NO')\n")
    page.click("#to-step-4")
    page.wait_for_selector("#step-4:not([hidden])")
    raw = calls(page, "/api/v4/packages/draft/preflight")[0]["raw_controls"]
    assert len(raw) == 1 and raw[0]["stdin"] == "2\n8\n3\n"
    assert not page.errors


def test_teacher_page_fits_a_phone(browser):
    page = open_page(browser, width=390)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    reach_step_three(page)
    assert page.evaluate("document.documentElement.scrollWidth") <= 390
    assert not page.errors


def test_graph_fields_and_reduced_limits_are_explained(browser):
    page = open_page(browser)
    page.evaluate("""TeacherWizard.showDraft({manifest: {id: 'g', fields: [
        {name: 'n', kind: 'int', min: 2, max: 51149, declared_max: 200000},
        {name: 'edges', kind: 'edges', min: 1, max: 51149, vertices_from: 'n', count_from: 'm', simple: true,
         weights: {min: 1, max: 1000000000000}}]}, provenance: {unresolved: []}, compiler: {blockers: []}})""")
    text = page.inner_text("#field-rows")
    assert "قائمة حواف" in text and "10^12" in text and "العقد من 1 إلى n" in text
    assert "200,000" in text and "51,149" in text  # the declared limit and the generated limit are both shown
    assert not page.errors


def test_environment_failure_is_not_blamed_on_the_reference(browser):
    page = open_page(browser)
    page.evaluate("""TeacherWizard.showReview({passed: false, checks: [
        {case: {n: 5}, status: 'infrastructure_error', matches: false}]})""")
    text = page.inner_text("#review-box")
    assert "Docker" in text and "شكل المدخلات" not in text
    assert not page.errors
