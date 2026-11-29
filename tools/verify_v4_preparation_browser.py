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
    args = parser.parse_args()
    pilot = args.pilot.resolve()
    report = json.loads((pilot / "report.json").read_text(encoding="utf-8"))
    fixture = report["cf4a"]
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
                expect(page.locator("#deep-prepare-quality")).to_be_visible(timeout=15000)
                expect(page.locator("#deep-prepare-publish")).to_be_disabled()
                page.locator("#deep-prepare-reviewed").check()
                expect(page.locator("#deep-prepare-publish")).to_be_enabled()
                page.screenshot(path=str(args.output / "operator-preparation.png"), full_page=True)
                page.goto(url + "/v4/catalog")
                page.locator("#problem").select_option("cf4a")
                page.locator("#student-source").fill("n=int(input())\nprint('YES' if n>2 and not n%2 else 'NO')\n")
                with page.expect_response(lambda response: response.url.endswith("/api/v4/catalog/analyze"), timeout=330000) as response:
                    page.locator("#analyze").click()
                result = response.value.json()
                assert response.value.ok, result
                assert result["status"] == "no_witness_found", result["status"]
                assert result["search"]["prepared_complete"]
                assert result["search"]["unique_executed"] == fixture["published_tests"]
                expect(page.locator("#verdict")).to_contain_text(str(fixture["published_tests"]) + "/" + str(fixture["published_tests"]))
                page.screenshot(path=str(args.output / "student-prepared-suite.png"), full_page=True)
                browser.close()
            assert not errors, errors
            print(json.dumps({"status": "passed", "operator_restored_job": True,
                              "student_prepared_tests": result["search"]["unique_executed"],
                              "browser_errors": errors}, ensure_ascii=True))
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
