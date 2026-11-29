"""Smoke-test the real operator and student UI against an isolated completed pilot."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import expect, sync_playwright
from verify_browser import available_browser

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot", type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--problem", choices=("cf4a", "cf492b"), default="cf4a")
    parser.add_argument("--knowledge-review-smoke", action="store_true")
    args = parser.parse_args()
    pilot = args.pilot.resolve()
    report = json.loads((pilot / "report.json").read_text(encoding="utf-8"))
    fixture = report[args.problem]
    assert fixture["job"]["status"] == "completed"
    args.output.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "PYTHONPATH": str(ROOT / "backend/src") + os.pathsep + os.environ.get("PYTHONPATH", ""),
           "ALGOXRAY_V4_PACKAGE_STORE": str(pilot / "catalog"),
           "ALGOXRAY_V4_PREPARATION_STORE": str(pilot / "prep"),
           "ALGOXRAY_V4_IMAGE": args.image}
    errors = []
    with (args.output / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "-m", "algoxray.cli", "serve", "--port", str(port)],
                                  cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(80):
                try:
                    with urllib.request.urlopen(url + "/api/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("Test server failed")
                    time.sleep(.25)
            else:
                raise RuntimeError("Test server did not start")
            with sync_playwright() as pw:
                executable = available_browser()
                browser = pw.chromium.launch(executable_path=executable, headless=True)
                page = browser.new_page(viewport={"width": 1360, "height": 950})
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url + "/v4")
                page.locator("#ux-tab-author").click()
                page.locator("#ux-author-step-2").click()
                expect(page.locator("#deep-prepare-start")).to_be_visible()
                page.evaluate("(id) => sessionStorage.setItem('algoxray-preparation-job', id)", fixture["job"]["job_id"])
                page.reload()
                page.locator("#ux-tab-author").click()
                page.locator("#ux-author-step-2").click()
                expect(page.locator("#deep-quality-counts")).to_be_visible(timeout=15000)
                expect(page.locator("#deep-prepare-publish")).to_be_disabled()
                page.locator("#deep-prepare-reviewed").check()
                expect(page.locator("#deep-prepare-publish")).to_be_enabled()
                if args.knowledge_review_smoke:
                    # This is an isolated authored development fixture and a
                    # simulated operator review, not approval of training data.
                    details = page.locator("#deep-knowledge-review").locator("xpath=ancestor::details[1]")
                    details.locator("summary").click()
                    expect(page.locator("#deep-knowledge-approve")).to_be_disabled()
                    page.locator("#deep-knowledge-rights").fill("Isolated browser test only; original authored development fixture.")
                    page.locator("#deep-knowledge-review").check()
                    expect(page.locator("#deep-knowledge-approve")).to_be_enabled()
                    page.locator("#deep-knowledge-approve").click()
                    expect(page.locator("#deep-knowledge-id")).to_have_value(__import__("re").compile(r"^[a-f0-9]{64}$"), timeout=15000)
                    page.locator("#deep-knowledge-revoke").click()
                    expect(page.locator("#deep-knowledge-status")).to_contain_text("تم سحب الدليل", timeout=15000)
                page.screenshot(path=str(args.output / "operator-preparation.png"), full_page=True)
                history = page.locator("#deep-load-history").locator("xpath=ancestor::details[1]")
                history.locator("summary").click()
                versions = page.locator("#catalog-published").locator("xpath=ancestor::details[1]")
                versions.locator("summary").click()
                page.locator("#catalog-published").select_option(fixture["job"]["package_key"])
                page.locator("#deep-load-history").click()
                expect(page.locator("#deep-rollback")).to_be_enabled()
                page.locator("#deep-rollback").click()
                expect(page.locator("#deep-edition-status")).to_contain_text("تمت استعادة الإصدار")
                page.locator("#deep-load-history").click()
                expect(page.locator("#deep-rollback")).to_be_enabled()
                page.locator("#deep-rollback").click()
                expect(page.locator("#deep-edition-status")).to_contain_text("تمت استعادة الإصدار")
                page.goto(url + "/v4/catalog")
                page.locator("#problem").select_option(args.problem)
                source = ("n=int(input())\ndp=[0,0,0]\nfor i in range(3):\n    dp[i]=n+i\n"
                          "print('YES' if n>2 and not n%2 else 'NO')\n" if args.problem == "cf4a" else
                          "n,L=map(int,input().split())\na=sorted(map(int,input().split()))\nprint(max(a[0], L-a[-1], max(((y-x)/2 for x,y in zip(a,a[1:])), default=0)))\n")
                page.locator("#student-source").fill(source)
                with page.expect_response(lambda response: response.url.endswith("/api/v4/catalog/analyze"), timeout=330000) as response:
                    page.locator("#analyze").click()
                result = response.value.json()
                assert response.value.ok, result
                assert result["status"] == "no_witness_found", result["status"]
                assert result["search"]["prepared_complete"]
                assert result["search"]["unique_executed"] == fixture["published_tests"]
                expect(page.locator("#verdict")).to_contain_text(str(fixture["published_tests"]) + "/" + str(fixture["published_tests"]))
                page.screenshot(path=str(args.output / "student-prepared-suite.png"), full_page=True)
                if args.problem == "cf4a":
                    binding = next(row for row in result["trace_tables"] if row["name"] == "dp")
                    events = result["witness"]["trace"]["events"]
                    step = next(index for index, event in enumerate(events)
                                if event["frame_id"] == binding["frame_id"] and event["locals"].get("dp", [0])[0] != 0)
                    page.locator("#tab-trace").click()
                    page.locator("#diagram-choice").select_option("trace_table")
                    page.locator("#step").evaluate("(slider, step) => {slider.value = step; slider.dispatchEvent(new Event('input'));}", step + 1)
                    expect(page.locator("#trace-table-grid .trace-cell-changed")).to_have_count(1)
                    expect(page.locator("#trace-table-caption")).to_contain_text(events[step]["event_id"])
                    page.set_viewport_size({"width": 390, "height": 844})
                    expect(page.locator("#trace-table-grid")).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    page.screenshot(path=str(args.output / "student-trace-table-mobile.png"), full_page=True)
                    page.set_viewport_size({"width": 1360, "height": 950})
                    page.locator("#student-source").fill("n=int(input())\nprint('YES' if n%2==0 else 'NO')\n")
                    with page.expect_response(lambda response: response.url.endswith("/api/v4/catalog/analyze"), timeout=330000) as failure:
                        page.locator("#analyze").click()
                    failed = failure.value.json()
                    assert failed["status"] == "observed_mismatch"
                    expected_artifact = failed["search"]["prepared_artifact_sha256"]
                    page.locator("#tab-repair").click()
                    page.locator("#candidate").fill(source)
                    with page.expect_response(lambda response: response.url.endswith("/api/v4/catalog/recheck"), timeout=330000) as recheck:
                        page.locator("#recheck").click()
                    verified = recheck.value.json()
                    assert verified["status"] == "passed_named_tests", verified["status"]
                    assert verified["prepared_planned"] == fixture["published_tests"]
                    assert verified["prepared_artifact_sha256"] == expected_artifact
                    assert len(verified["checks"]) == verified["planned_cases"]
                browser.close()
            assert not errors, errors
            print(json.dumps({"status": "passed", "operator_restored_job": True,
                              "catalog_rollback_smoke": True,
                              "student_prepared_tests": result["search"]["unique_executed"],
                              "trace_table_smoke": args.problem == "cf4a",
                              "prepared_recheck_smoke": args.problem == "cf4a",
                              "knowledge_review_smoke": args.knowledge_review_smoke, "browser_errors": errors}, ensure_ascii=True))
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
