"""Screenshots for the paper and the demo, from the real held-out packages.

For each problem the package is rebuilt from the final journey's manifest
(same reference, published examples and harness witness as controls). The
wrong solution is the harness's injected bug; its analysis is computed on the
witness the journey found, with the authored-fixture guest on the host (the
reference and the bug are harness code, not third-party code), then served to
the real student page on a scratch port with a scratch store. Never 8014.
Deterministic hints only (no model call), as /learning/analyze returns them.
"""
import argparse, json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

SRC = Path(os.environ["ALGOXRAY_SRC"])
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SRC), str(SRC.parents[1] / "tools")]
from playwright.sync_api import expect, sync_playwright
from verify_browser import available_browser
import verify_dynamic_journey as J
from algoxray.v4_catalog import public_problem, student_analysis
from algoxray.v4_contracts import parse_stdin, serialize, validate_package
from algoxray.v4_engine import analyze_package
from algoxray.v4_isolation import GUEST
from algoxray.learning_hints import evidence


def guest(source, stdin, *, mode="trace_profile", trace_limit=0, cancel=None, **_):
    if cancel is not None and cancel.is_set():
        return {"status": "cancelled"}
    return json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", GUEST], timeout=60,
        input=json.dumps({"source": source, "stdin": stdin, "seconds": 3, "trace_limit": trace_limit, "mode": mode}).encode()))


def build(pid, rows, cache):
    spec = J.ALL_CASES[pid]
    row = json.loads((rows / (pid + ".json")).read_text(encoding="utf-8"))
    m = row["draft"]["manifest"]; d = J.source(pid, cache)
    controls, seen = [], set()
    for raw, expected, origin in [(spec["witness"], spec["oracle"](spec["witness"]), "independent_calculation")] + \
            [(x["stdin"], x["stdout"], "published") for x in d["samples"]]:
        c = parse_stdin(m, raw); key = serialize(m, c)
        if key not in seen:
            controls.append({"case": c, "expected": expected.strip(), "origin": origin}); seen.add(key)
    pkg = validate_package({"manifest": m, "reference": spec["reference"], "controls": controls, "intake": d["intake"],
        "catalog": {"version": 1, "url": spec["url"], "reference_language": "python",
                    "reference_origin": "Held-out test reference written for this harness", "trust_basis": "development_reference",
                    "visualization": "execution"}, "test_plan": {"version": 1, "patterns": {}}})
    old, new = spec["bug"]; wrong = spec["reference"].replace(old, new, 1)
    witness = row["student_wrong"]["witness_stdin"]
    report = student_analysis(pkg, analyze_package(pkg, wrong, case=parse_stdin(m, witness), reduce_calls=0, run=guest, generator="catalog"))
    assert report["status"] == "observed_mismatch", (pid, report["status"])
    report["learning_hints"] = evidence(report)[0]
    return pkg, wrong, report


def capture(base, out, browser_path, items):
    errors, shots, layout = [], [], []
    listing = [public_problem(pkg) for pkg, _, _ in items.values()]
    by_id = {pkg["manifest"]["id"]: report for pkg, _, report in items.values()}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2)
        page.on("pageerror", lambda e: errors.append(str(e)))

        def api(route):
            url = route.request.url
            if url.endswith("/api/v4/catalog"):
                return route.fulfill(status=200, content_type="application/json", body=json.dumps(listing))
            if url.endswith("/learning/analyze"):
                body = json.loads(route.request.post_data)
                return route.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({**by_id[body["problem_id"]], "analysis_id": body["analysis_id"]}))
            return route.fulfill(status=404, content_type="application/json", body=json.dumps({"detail": "not part of this capture"}))
        page.route("**/api/v4/catalog**", api)
        page.goto(base + "/v4/catalog")
        expect(page.locator("#problem option")).to_have_count(len(listing) + 1, timeout=15_000)
        for name, (pkg, source, report) in items.items():
            pid = pkg["manifest"]["id"]
            page.locator("#problem-search").fill(pid)
            expect(page.locator("#problem")).to_have_value(pid)
            page.locator("#student-source").fill(source)
            page.locator("#analyze").click()
            expect(page.locator("#results")).to_be_visible(timeout=20_000)
            for tab in ("judgment", "trace", "hints"):
                page.locator("#tab-" + tab).click()
                if tab == "trace" and report.get("diagram", {}).get("kind") == "graph":
                    step = page.locator("#step"); step.fill(step.get_attribute("max"))
                    expect(page.locator("#diagram-graph")).to_be_visible()
                page.wait_for_timeout(400)
                path = out / f"{name}-{tab}.png"
                page.locator("#results").screenshot(path=str(path))
                shots.append(str(path))
                layout.append({'shot': path.name, 'text': page.locator('#results').inner_text()[:3000], 'results': page.evaluate('() => { const r = document.querySelector("#results").getBoundingClientRect(); return {y: r.y + scrollY, h: r.height, w: r.width}; }'), 'boxes': page.evaluate('''() => [...document.querySelectorAll("#results h2, #results h3, #results svg, #results canvas, #results pre, #results table, #results ol, #results ul")].filter(e => e.offsetParent).map(e => { const r = e.getBoundingClientRect(); return {tag: e.tagName, id: e.id, cls: e.className && e.className.baseVal === undefined ? e.className : '', x: r.x + scrollX, y: r.y + scrollY, w: r.width, h: r.height, text: (e.innerText || '').slice(0, 80)}; })''')})
        browser.close()
    (out / "layout.json").write_text(json.dumps(layout, ensure_ascii=False, indent=1), encoding="utf-8")
    assert not errors, errors
    return shots


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--only", nargs="+", default=["938D", "862B"])
    p.add_argument("--port", type=int, default=18961)
    a = p.parse_args()
    assert a.port != 8014, "Never use the running site"
    a.out.mkdir(parents=True, exist_ok=True)
    items = {pid: build(pid, a.rows, a.cache) for pid in a.only}
    env = {**os.environ, "PYTHONPATH": str(ROOT / "backend/src"), "ALGOXRAY_V4_PACKAGE_STORE": str(a.out / "store")}
    with (a.out / "server.log").open("w") as log:
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "algoxray.api:app", "--host", "127.0.0.1", "--port", str(a.port)],
                                  cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            base = f"http://127.0.0.1:{a.port}"
            for _ in range(60):
                try:
                    urllib.request.urlopen(base + "/v4/catalog", timeout=2); break
                except OSError:
                    time.sleep(0.5)
            shots = capture(base, a.out, available_browser(), items)
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
    summary = {pid: {"witness": rep.get("witness", {}).get("stdin"), "diagram": {k: rep.get("diagram", {}).get(k) for k in ("kind", "too_large")},
                     "hints": len(rep.get("learning_hints", [])), "overlays": [o["name"] for o in rep.get("vertex_overlays", [])]}
               for pid, (_, _, rep) in items.items()}
    (a.out / "capture.json").write_text(json.dumps({"shots": shots, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("CAPTURE_OK", json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()