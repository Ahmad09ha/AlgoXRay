"""1.4: the graph diagram in a real browser, desktop 1280px and mobile 390px.

The page and its scripts come from a local server on a scratch port with a
scratch package store (never the site on 8014). The catalog list and analysis
responses are real backend outputs (`public_problem`, `student_analysis` over
`analyze_package`) computed here with the authored-fixture guest, without
Docker, and served through request interception, so the page renders exactly
what the API returns for these packages.
"""
import argparse, json, os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend/src"), str(ROOT / "tools")]
from playwright.sync_api import expect, sync_playwright
from verify_browser import available_browser
from algoxray.v4_catalog import public_problem, student_analysis
from algoxray.v4_contracts import parse_stdin, validate_manifest, validate_package
from algoxray.v4_engine import analyze_package
from algoxray.v4_isolation import GUEST


def guest(source, stdin, *, mode="trace_profile", trace_limit=0, cancel=None):
    if cancel is not None and cancel.is_set():
        return {"status": "cancelled"}
    return json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", GUEST], timeout=30,
        input=json.dumps({"source": source, "stdin": stdin, "seconds": 2, "trace_limit": trace_limit, "mode": mode}).encode()))


def package(pid, title, fields, lines, reference, controls):
    m = validate_manifest({"schema_version": 2, "id": pid, "title": title, "statement": title + ".", "output": "tokens",
                           "fields": fields, "lines": lines})
    return validate_package({"manifest": m, "reference": reference, "test_plan": {"version": 1, "patterns": {}},
        "controls": [{"case": parse_stdin(m, raw), "expected": out, "origin": "independent_calculation"} for raw, out in controls],
        "catalog": {"version": 1, "url": "", "reference_language": "python", "reference_origin": "Browser check fixture",
                    "trust_basis": "development_reference", "visualization": "execution"}})


SIZE = [{"name": "n", "kind": "int", "min": 2, "max": 40}, {"name": "m", "kind": "int", "min": 1, "max": 60}]
DIJKSTRA = """import heapq
n, m = map(int, input().split())
g = [[] for _ in range(n + 1)]
for _ in range(m):
    a, b, w = map(int, input().split())
    g[a].append((b, w))
    g[b].append((a, w))
d = [float('inf')] * (n + 1)
d[1] = 0
h = [(0, 1)]
while h:
    c, x = heapq.heappop(h)
    if c > d[x]:
        continue
    for y, w in g[x]:
        if c + w < d[y]:
            d[y] = c + w
            heapq.heappush(h, (c + w, y))
print(d[n])
"""
TREE = "n = int(input())\nfor _ in range(n - 1):\n    input()\nprint(n - 1)\n"
CASES = {
    "weighted": (package("graph_browser_weighted", "Weighted path", SIZE + [{"name": "e", "kind": "edges", "min": 1, "max": 40,
                 "vertices_from": "n", "count_from": "m", "simple": True, "weights": {"min": 1, "max": 100}}], [["n", "m"], ["e"]],
                 DIJKSTRA, [("2 1\n1 2 5\n", "5")]),
                 DIJKSTRA.replace("print(d[n])", "print(d[n - 1])"), "4 4\n1 2 1\n2 3 2\n3 4 1\n1 4 7\n"),
    "large": (package("graph_browser_large", "Large tree", [SIZE[0], {"name": "e", "kind": "edges", "min": 1, "max": 40,
              "vertices_from": "n", "tree": True}], [["n"], ["e"]], TREE, [("2\n1 2\n", "1")]),
              TREE.replace("print(n - 1)", "print(n)"), "30\n" + "".join(f"{i} {i + 1}\n" for i in range(1, 30))),
}


def reports():
    out = {}
    for name, (pkg, source, stdin) in CASES.items():
        case = parse_stdin(pkg["manifest"], stdin)
        out[name] = (pkg, source, student_analysis(pkg, analyze_package(pkg, source, case=case, reduce_calls=0, run=guest,
                                                                       generator="catalog")))
        assert out[name][2]["status"] == "observed_mismatch", (name, out[name][2]["status"])
    return out


def verify(base, target, browser_path, results):
    errors, unexpected, checks = [], [], {}
    listing = [public_problem(pkg) for pkg, _, _ in results.values()]
    by_id = {pkg["manifest"]["id"]: report for pkg, _, report in results.values()}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=browser_path, headless=True)
        for label, viewport in (("desktop", {"width": 1280, "height": 900}), ("mobile", {"width": 390, "height": 844})):
            page = browser.new_page(viewport=viewport)
            page.on("pageerror", lambda event: errors.append(str(event)))
            seen = []
            page.on("request", lambda r: seen.append(r.method + " " + r.url))
            page.on("requestfailed", lambda r: seen.append("FAILED " + r.url + " " + str(r.failure)))
            page.on("console", lambda m: seen.append("console " + m.type + " " + m.text[:200]))

            def api(route):
                def send(data, status=200):
                    route.fulfill(status=status, content_type="application/json", body=json.dumps(data))
                url = route.request.url
                try:
                    if url.endswith("/api/v4/catalog"):
                        return send(listing)
                    if url.endswith("/learning/analyze"):
                        body = json.loads(route.request.post_data)
                        # The API echoes the page's analysis id; the page ignores any other.
                        return send({**by_id[body["problem_id"]], "analysis_id": body["analysis_id"]})
                    unexpected.append(url)
                    return send({"detail": "not part of this check"}, 404)
                except Exception as exc:
                    errors.append("route: " + repr(exc))
                    raise
            page.route("**/api/v4/catalog**", api)
            page.goto(base + "/v4/catalog")
            try:
                expect(page.locator("#problem option")).to_have_count(len(listing) + 1, timeout=15_000)
            except AssertionError:
                page.screenshot(path=str(target / f"failed-{label}.png"), full_page=True)
                state = page.evaluate("""() => ({options: [...document.getElementById('problem').options].map(o => o.value),
                    statement: document.getElementById('statement').textContent.slice(0, 120),
                    status: document.getElementById('status').textContent, busy: document.body.getAttribute('aria-busy')})""")
                raise AssertionError(json.dumps({"state": state, "errors": errors, "unexpected": unexpected, "seen": seen[-12:]}))
            for name, (pkg, source, report) in results.items():
                pid = pkg["manifest"]["id"]
                # A fresh page selects nothing; the search box picks the first match, as a student would.
                page.locator("#problem-search").fill(pid)
                expect(page.locator("#problem")).to_have_value(pid)
                page.locator("#student-source").fill(source)
                page.locator("#analyze").click()
                try:
                    expect(page.locator("#results")).to_be_visible(timeout=15_000)
                    expect(page.locator("#tab-trace")).to_be_visible()
                except AssertionError:
                    page.screenshot(path=str(target / f"failed-{label}-{name}.png"), full_page=True)
                    state = page.evaluate("""() => ({status: document.getElementById('status').textContent,
                        results: !document.getElementById('results').hidden, analyze: document.getElementById('analyze').disabled})""")
                    raise AssertionError(json.dumps({"state": state, "errors": errors, "seen": seen[-8:]}))
                page.locator("#tab-trace").click()
                diagram = report["diagram"]
                if diagram.get("too_large"):
                    expect(page.locator("#diagram-too-large")).to_be_visible()
                    expect(page.locator("#diagram-graph")).to_be_hidden()
                    checks[label + ":" + name] = {"too_large": True, "size": diagram["size"]}
                else:
                    graph = page.locator("#diagram-graph")
                    expect(graph).to_be_visible()
                    expect(graph.locator(".graph-node")).to_have_count(len(diagram["vertices"]))
                    expect(graph.locator(".graph-edge")).to_have_count(len(diagram["edges"]))
                    assert graph.locator(".graph-edge[marker-end]").count() == 0, "undirected edges drawn with arrows"
                    expect(graph.locator(".graph-weight")).to_have_text([str(w) for w in diagram["weights"]])
                    page.locator("#diagram-edges summary").click()
                    expect(page.locator("#diagram-edge-list")).to_contain_text("1 — 2 · 1")
                    layout = page.evaluate("""() => {
                        const box = e => e.getBoundingClientRect();
                        const svg = box(document.getElementById('diagram-graph'));
                        const nodes = [...document.querySelectorAll('#diagram-graph .graph-node circle')].map(box);
                        const weights = [...document.querySelectorAll('#diagram-graph .graph-weight')].map(box);
                        const hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
                        return {svg_width: svg.width, inside: svg.left >= 0 && svg.right <= innerWidth,
                                covered: weights.filter(w => nodes.some(n => hit(w, n))).length,
                                node_px: nodes.length ? nodes[0].width : 0};
                    }""")
                    assert layout["inside"] and layout["covered"] == 0 and layout["node_px"] >= 16, layout
                    overlay = report["vertex_overlays"][0]
                    expect(page.locator("#diagram-overlay-picker")).to_be_visible()
                    step = page.locator("#step")
                    step.fill(step.get_attribute("max"))
                    expect(page.locator("#diagram-state")).to_contain_text("كما رُصدت")
                    shown = graph.locator(".graph-distance").all_text_contents()
                    # After the last step every distance is final: 0, 1, 3, 4 for vertices 1..4.
                    assert shown == ["0", "1", "3", "4"], shown
                    step.fill("1")
                    first = graph.locator(".graph-distance").all_text_contents()
                    checks[label + ":" + name] = {"overlay": overlay["name"], "last": shown, "first": first, "layout": layout}
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), label + " horizontal overflow"
                page.screenshot(path=str(target / f"graph-{label}-{name}.png"), full_page=True)
            page.close()
        browser.close()
    assert not errors, errors
    assert not unexpected, unexpected
    return checks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=18961)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--browser")
    a = p.parse_args()
    assert a.port != 8014, "Never use the running site"
    a.out.mkdir(parents=True, exist_ok=False)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", a.port))
    results = reports()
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
            checks = verify(base, a.out, a.browser or available_browser(), results)
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    (a.out / "graph-browser.json").write_text(json.dumps({"commit": commit, "checks": checks}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("GRAPH_BROWSER_OK", json.dumps(checks, ensure_ascii=False))


if __name__ == "__main__":
    main()
