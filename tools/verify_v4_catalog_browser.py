"""Exercise the student catalog against a running local V4 server."""
import argparse
import json
import subprocess
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from verify_browser import available_browser


INCORRECT = """n, length = map(int, input().split())
positions = sorted(map(int, input().split()))
radius = max(((b-a)/2 for a, b in zip(positions, positions[1:])), default=0)
print(radius)
"""
CORRECT = """n, length = map(int, input().split())
positions = sorted(map(int, input().split()))
radius = max(positions[0], length - positions[-1])
for i in range(1, n):
    radius = max(radius, (positions[i] - positions[i-1])/2)
print(radius)
"""
PARTIAL = CORRECT.replace("(positions[i] - positions[i-1])/2", "(positions[i] - positions[i-1])//2")
LARGE = CORRECT.replace("print(radius)", "print(radius + 2 * (length == 10**9 and min(positions) == length))")


def verify(base_url, target, browser_path):
    reports = {}
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1320, "height": 1000}, accept_downloads=True)
        page.on("pageerror", lambda event: errors.append(str(event)))
        requests = []
        page.on("request", lambda request: requests.append(request.url) if request.method == "POST" and not request.url.endswith("/catalog/learning/explain") else None)

        def tab(name):
            page.locator("#tab-" + name).click()

        def run(name, button="#analyze", endpoint="/learning/analyze"):
            with page.expect_response(lambda r: r.url.endswith("/api/v4/catalog" + endpoint), timeout=190_000) as response:
                page.locator(button).click()
            result = response.value.json()
            assert response.value.ok, (name, result)
            reports[name] = result
            expect(page.locator(button)).to_be_enabled(timeout=15_000)
            return result

        page.goto(base_url + "/v4/catalog")
        expect(page.locator("#problem")).to_have_value("cf492b")
        assert page.locator("#package,#reference-source,#trusted").count() == 0
        source = page.locator("#student-source")
        expect(page.locator("#problem-format")).to_be_visible()
        page.locator("#source-file").set_input_files(
            {"name": "lanterns.py", "mimeType": "text/x-python", "buffer": INCORRECT.encode("utf-8")}
        )
        expect(source).to_have_value(INCORRECT)
        expect(page.locator("#editor-filename")).to_have_text("lanterns.py")
        assert page.locator("#editor-lines").inner_text().split() == ["1", "2", "3", "4", "5"]
        page.screenshot(path=str(target / "catalog-editor.png"), full_page=True)
        bad = run("wrong_answer")
        assert bad["status"] == "observed_mismatch", bad["status"]
        assert tuple(bad["reduction"]["reduced_complexity"]) < tuple(bad["reduction"]["original_complexity"])
        assert bad["replay_count"] == 3
        expect(page.locator("#lanterns")).to_be_visible()
        expect(page.locator("#student-radius")).to_contain_text("حلّك")
        expect(page.locator("#reference-radius")).to_contain_text("المرجع")
        expect(page.locator("#lantern-summary")).to_contain_text("أجزاء ما غطّاها حلّك")
        expect(page.locator("#levels li")).to_have_count(6)
        expect(page.locator("#levels meter")).to_have_count(6)
        assert page.locator("#levels meter").evaluate_all("meters => meters.some(meter => meter.value > 0)")
        expect(page.locator("#witness")).to_have_attribute("data-comparison", "rejected")
        count = len(requests)
        page.locator("#show-original-case").click()
        expect(page.locator("#stdin")).to_have_text(bad["original_witness"]["stdin"])
        page.locator("#show-reduced-case").click()
        expect(page.locator("#stdin")).to_have_text(bad["witness"]["stdin"])
        assert len(requests) == count
        page.screenshot(path=str(target / "catalog-judgment.png"), full_page=True)
        page.locator("#view-trace-map").click()
        expect(page.locator("#execution-map")).to_be_visible()
        expect(page.locator('#event-path [aria-current="step"] small')).to_have_text("E1")
        expect(page.locator("#event-label")).not_to_be_empty()
        page.locator("#next-event").click()
        expect(page.locator("#event-label")).to_contain_text("قبل تنفيذ السطر")
        page.screenshot(path=str(target / "catalog-trace.png"), full_page=True)
        tab("hints")
        expect(page.locator("#hint-list li")).to_have_count(1)
        page.locator("#next-hint").click()
        expect(page.locator("#hint-list li")).to_have_count(2)
        page.screenshot(path=str(target / "catalog-hints.png"), full_page=True)
        with page.expect_download() as downloaded:
            page.locator("#export").click()
        exported = json.loads(Path(downloaded.value.path()).read_text(encoding="utf-8"))
        assert exported["analysis"]["analysis_id"] == bad["analysis_id"]
        for forbidden in ("reference_source", "reference_graph", "explanation_key", "twice ="):
            assert forbidden not in json.dumps(exported)
        assert len(requests) == count, "Reading a report must not run another analysis"

        tab("repair")
        page.locator("#candidate").fill(PARTIAL)
        partial = run("partial_repair", "#recheck", "/recheck")
        assert partial["status"] == "not_passed_or_inconclusive"
        assert all(row["status"] == "match" for row in partial["checks"][:2])
        assert any(row["kind"] not in ("witness", "original_witness") and row["status"] == "not_passed"
                   for row in partial["checks"])
        page.locator("#candidate").fill(CORRECT)
        fixed = run("verified_repair", "#recheck", "/recheck")
        assert fixed["status"] == "passed_named_tests"
        assert {"witness", "original_witness"} <= {row["kind"] for row in fixed["checks"]}

        source.fill(LARGE)
        large = run("large_witness")
        assert large["status"] == "observed_mismatch" and large["original_case"]["n"] == 1000, (large["status"], large.get("original_case", {}).get("n"))
        assert large["witness"]["case"]["n"] < 1000
        assert large["run_report"]["source_sha256"] != bad["run_report"]["source_sha256"]
        page.screenshot(path=str(target / "catalog-large.png"), full_page=True)

        page.locator("#specific-input summary").click()
        source.fill(CORRECT)
        stdin = page.locator("#manual-input")
        stdin.fill("2 10\n1 11")
        with page.expect_response(lambda r: r.url.endswith("/catalog/learning/analyze")) as rejected:
            page.locator("#trace-run").click()
        assert rejected.value.status == 422
        expect(page.locator("#trace-run")).to_be_enabled()
        stdin.fill("1000 10\n" + "10 0 " * 500)
        analyzed = run("truncated_trace", "#trace-run")
        assert analyzed["status"] == "no_witness_found"
        assert analyzed["witness"]["trace"]["trace_status"] == "truncated"
        assert analyzed["witness"]["judgment"]["status"] == "accepted"
        expect(page.locator("#trace-summary")).to_contain_text("مقتطع")

        page.locator("#problem").select_option("cf4a")
        source.fill("w = int(input())\nprint('YES' if w % 2 == 0 else 'NO')\n")
        second = run("second_problem")
        assert second["status"] == "observed_mismatch" and second["witness"]["case"] == {"w": 2}
        page.set_viewport_size({"width": 430, "height": 890})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(target / "catalog-mobile.png"), full_page=True)
        page.locator("#view-trace-map").click()
        expect(page.locator("#chart-variable")).to_have_value("w")
        expect(page.locator("#variable-plot circle").first).to_be_visible()
        page.locator("#event-path button").last.click()
        expect(page.locator("#variable-caption")).to_contain_text("كانت القيمة 2")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.screenshot(path=str(target / "catalog-mobile-trace.png"), full_page=True)
        assert not errors, errors
        browser.close()
    return reports


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18949)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--browser")
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=False)
    results = verify(f"http://127.0.0.1:{options.port}", options.out, options.browser or available_browser())
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    (options.out / "catalog-runs.json").write_text(json.dumps({"commit": commit, "reports": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {name: {"status": result["status"], "id": result["analysis_id"],
                      "worker_calls": result["run_report"]["physical_executions"]}
               for name, result in results.items()}
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
