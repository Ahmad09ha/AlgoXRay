"""AX issues 2026-12-02: student page fixes (problem list, re-verify summary, performance words)."""
from urllib.parse import urlparse

import pytest

from algoxray.paths import WEB

PROBLEMS = """[
 {id: 'cf492b', code: '492B', title: '492B · Vanya and Lanterns', tags: ['sorting'], statement: 'Lanterns', trust_basis: 'development_reference'},
 {id: 'cf4a', code: '4A', title: '4A · Watermelon', tags: ['math'], statement: 'Watermelon', trust_basis: 'development_reference'},
 {id: 'v3_x', code: '492B', title: 'B. Vanya and Lanterns', tags: ['binary search'], statement: 'Lanterns again', trust_basis: 'accepted_reported_by_curator'},
 {id: 'v3_y', code: '71A', title: 'A. Way Too Long Words', tags: [], statement: 'Words', trust_basis: 'accepted_reported_by_curator'}
]"""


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
            page.wait_for_function("typeof window.ProblemPicker !== 'undefined' && typeof window.RecheckSummary !== 'undefined' && typeof window.CatalogPerformance !== 'undefined' && typeof filterProblems === 'function'")
            yield page
        finally:
            browser.close()


def load(page):
    page.evaluate("p => { problems = eval(p); document.getElementById('problem-search').value = ''; "
                  "document.getElementById('problem').value = ''; filterProblems('', false); }", PROBLEMS)


def test_the_list_is_usable_on_first_load_without_a_search(page):
    load(page)
    items = page.locator("#problem-list .pp-item")
    assert items.count() == 4
    assert not page.locator("#problem").is_disabled()
    assert page.locator("#analyze").is_disabled()
    assert items.nth(0).locator(".pp-code").inner_text() == "492B"
    assert items.nth(0).locator(".pp-title").inner_text() == "Vanya and Lanterns"
    assert items.nth(2).locator(".pp-title").inner_text() == "Vanya and Lanterns"


def test_paste_then_choose_keeps_the_code_and_enables_analysis(page):
    load(page)
    page.locator("#student-source").fill("print(1)\n")
    page.locator("#problem-list .pp-item").nth(1).click()
    assert page.locator("#problem").input_value() == "cf4a"
    assert page.locator("#problem-list .pp-item").nth(1).get_attribute("aria-selected") == "true"
    assert page.locator("#student-source").input_value() == "print(1)\n"
    assert not page.locator("#analyze").is_disabled()
    assert "Watermelon" in page.locator("#statement").inner_text()


def test_keyboard_moves_through_the_list(page):
    load(page)
    page.locator("#problem-list").focus()
    page.keyboard.press("ArrowDown")
    assert page.locator("#problem").input_value() == "cf492b"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert page.locator("#problem").input_value() == "v3_x"
    page.keyboard.press("End")
    assert page.locator("#problem").input_value() == "v3_y"


def test_two_entries_with_one_code_show_where_they_came_from(page):
    load(page)
    metas = page.locator("#problem-list .pp-item .pp-meta")
    texts = [metas.nth(i).inner_text() for i in range(metas.count())]
    assert any("مثال تدريبي" in t for t in texts) and any("أضافها أستاذ" in t for t in texts)


def test_search_and_empty_state(page):
    load(page)
    page.locator("#problem-search").fill("watermelon")
    assert page.locator("#problem-list .pp-item").count() == 1
    page.locator("#problem-search").fill("zzz-none")
    assert page.locator("#problem-list .pp-item").count() == 0
    assert "لا توجد مسائل مطابقة" in page.locator("#problem-list").inner_text()
    page.locator("#problem-search").fill("")
    assert page.errors == []


RECHECK = """(() => {
  const rows = [{kind: 'witness', status: 'match'}, {kind: 'original_witness', status: 'match'}, {kind: 'owner_control', status: 'match'}];
  for (let i = 0; i < 17; i++) rows.push({kind: 'prepared_regression', status: 'match'});
  for (let i = 0; i < 8; i++) rows.push({kind: 'generated_regression', status: 'match', case: {n: i}, expected: String(i), actual: String(i)});
  return rows;
})()"""


def test_recheck_shows_counts_by_kind_not_one_chip_per_check(page):
    page.evaluate("rows => RecheckSummary.render(document.getElementById('checks'), "
                  "{checks: eval(rows), planned_cases: 28, candidate_source: 'print(2)\\n'}, 'print(1)\\n')", RECHECK)
    items = page.locator("#checks > li")
    assert items.count() < 10
    assert "28 فحصاً منفّذاً" in items.nth(0).inner_text() and "28 اجتاز" in items.nth(0).inner_text()
    groups = page.locator("#checks li.rc-group")
    assert groups.count() == 5
    assert "17 / 17" in page.locator("#checks li.rc-group[data-kind='prepared_regression']").inner_text()
    assert "print(2)" in page.locator("#checks li.rc-diff").inner_text()
    assert "لا يثبت صحة الحل" in page.locator("#checks").inner_text()


def test_recheck_lists_failures_first_and_hides_published_details(page):
    page.evaluate("""() => RecheckSummary.render(document.getElementById('checks'), {planned_cases: 4, checks: [
        {kind: 'witness', status: 'match'},
        {kind: 'generated_regression', status: 'not_passed', case: {n: 5}, expected: '10', actual: '9', execution_status: 'ok'},
        {kind: 'prepared_regression', status: 'not_passed'}]}, '')""")
    head = page.locator("#checks li.rc-totals")
    assert "1 فشل" not in head.inner_text() and "2 فشل" in head.inner_text() and "1 لم يُنفّذ" in head.inner_text()
    failures = page.locator("#checks li.rc-failure")
    assert failures.count() == 2
    failures.nth(0).evaluate("li => { li.querySelector('details').open = true; }")
    assert "10" in failures.nth(0).inner_text() and "9" in failures.nth(0).inner_text()
    failures.nth(1).evaluate("li => { li.querySelector('details').open = true; }")
    assert "لا تُعرض للطالب" in failures.nth(1).inner_text()
    assert page.errors == []


def test_performance_explains_estimates_and_average_per_entry(page):
    page.evaluate("""() => CatalogPerformance.showAnalysis(
        {complexity: {size_field: null, blocks: [{kind: 'module', line: 1, end_line: 9, estimate: null}], lines: [], tips: [], suggested_sizes: []}},
        {trace: {events: [], profile: {execution_wall_ns: 492200, blocks: [{kind: 'for', line: 3, end_line: 9, hits: 2, inclusive_wall_ns: 28000}]}}},
        () => {})""")
    rows = page.locator("#performance-blocks tbody tr")
    assert rows.count() == 2
    cells = rows.nth(1).locator("td")
    assert cells.count() == 5 and cells.nth(3).text_content() == "14.0 µs"
    assert "ما تعرّفنا على متغير حجم المدخل" in page.locator("#performance-scope").text_content()
    page.evaluate("""() => CatalogPerformance.showAnalysis(
        {complexity: {size_field: 't', blocks: [{kind: 'module', line: 1, end_line: 9, estimate: 'O(t)'}], lines: [], tips: [], suggested_sizes: [10, 100, 1000]}},
        {trace: {events: [], profile: {execution_wall_ns: 1, blocks: []}}}, () => {})""")
    assert page.locator("#performance-complexity").text_content() == "O(t)"
    assert page.locator("#performance-sizes").input_value() == "10, 100, 1000"
    assert "عدد حالات الاختبار" in page.locator("#performance-scope").text_content()
