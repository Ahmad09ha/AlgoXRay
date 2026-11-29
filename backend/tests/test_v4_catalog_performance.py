import json

from algoxray.paths import ROOT
from algoxray.v4_block_complexity import analyze_blocks
from algoxray.v4_contracts import digest, parse_stdin, serialize
from algoxray.v4_optimization import compare_performance


def fixture(name):
    return json.loads((ROOT / "fixtures" / "v4_catalog" / (name + ".json")).read_text(encoding="utf-8"))


def test_catalog_complexity_estimates_recognized_blocks_without_guessing_while():
    manifest = fixture("cf492b")["manifest"]
    code = """n, length = map(int, input().split())
a = list(map(int, input().split()))
a.sort()
total = 0
for i in range(n):
    for j in range(1, n):
        total += a[i] + a[j]
print(total)
"""
    result = analyze_blocks(code, manifest)
    assert result["size_field"] == "n"
    blocks = {row["line"]: row["estimate"] for row in result["blocks"]}
    assert blocks == {1: "O(n^2)", 5: "O(n^2)", 6: "O(n)"}
    assert next(row for row in result["lines"] if row["line"] == 3)["estimate"] == "O(n log n)"
    unknown = analyze_blocks(code.replace("for j in range(1, n):", "while check(j):"), manifest)
    assert all(row["estimate"] is None for row in unknown["blocks"])
    mutated = analyze_blocks(code.replace("a.sort()", "n = int(input())"), manifest)
    assert mutated["size_field"] is None and all(row["estimate"] is None for row in mutated["blocks"])
    assert analyze_blocks("f = lambda n: n\n", manifest)["blocks"][0]["estimate"] is None


def test_speedup_requires_paired_measurements_and_checked_outputs():
    package = fixture("cf4a")
    manifest = package["manifest"]
    inputs = [{"size": None, "case": {"w": 2}, "stdin": serialize(manifest, {"w": 2})}]
    calls = []

    def worker(source, stdin, **options):
        assert options["mode"] == "benchmark_uninstrumented" and options["trace_limit"] == 0
        weight = parse_stdin(manifest, stdin)["w"]
        calls.append((source, weight))
        output = "YES" if weight >= 4 and weight % 2 == 0 else "NO"
        if source == "wrong" and weight == 8:
            output = "NO"
        clock = 3000 if source == "old" else 1000
        return {"status": "ok", "stdout": output, "profile": {"method": "uninstrumented_execution",
                "execution_wall_ns": clock, "execution_cpu_ns": clock}}

    faster = compare_performance(package, "old", "fast", inputs, run=worker)
    assert faster["status"] == "faster" and faster["points"][0]["paired_speedup"] == 3
    assert faster["run_report"]["package_sha256"] == digest(package)
    assert [source for source, weight in calls if weight == 2 and source in ("old", "fast")] == ["old", "fast", "fast", "old", "old", "fast"]
    wrong = compare_performance(package, "old", "wrong", inputs, run=worker)
    assert wrong["status"] == "candidate_failed"
    assert compare_performance(package, "fast", "same", inputs, run=worker)["status"] == "overlap"
