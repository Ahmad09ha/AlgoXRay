"""Private browser projection must preserve evidence status and escape input."""
import copy
import pytest
from algoxray.v4_composed_review import review_package
from algoxray.v4_composed_review_browser import render_review_html
from test_v4_composed_lifecycle import fixture

def private_fixture():
    package = fixture()
    package["manifest"]["title"] = '<img src=x onerror="alert(1)">'
    package["manifest"]["statement"] = (
        "Task\nInput\nn is from 1 to 4. Values are -1 or 1 to 3.\n"
        "Output\nPrint the sum. <script>alert(1)</script>"
    )
    report = review_package(package, [{"path": "/output", "quote": "Print the sum. <script>alert(1)</script>"}])
    return package, report

def test_read_only_projection_retains_scope_and_missing_claims():
    package, report = private_fixture()
    page = render_review_html(package, report)
    assert "Public admission is disabled" in page
    assert "semantic review" in page.lower()
    assert "Missing or unmatched evidence" in page
    assert "Quotation matched; semantic review pending" in page
    assert page.count('class="claim') >= len(report["claims"])
    for i, row in enumerate(report["claims"]):
        assert f'id="claim-{i}"' in page
        if row["path"] in report["missing_evidence"]:
            assert f'href="#claim-{i}"' in page
    assert report["package_sha256"] in page
    assert report["statement_sha256"] in page
    assert report["grammar_sha256"] in page
    assert "<script>" not in page and "<img" not in page
    assert "&lt;script&gt;" in page and "&lt;img" in page
    assert "<form" not in page and "<button" not in page
    assert "Content-Security-Policy" in page
    assert "reference" not in page.lower() or package["reference"] not in page

@pytest.mark.parametrize("key,value", [
    ("public_admission", True), ("requires_semantic_review", False),
    ("grammar_sha256", "0"*64), ("missing_evidence", []),
])
def test_modified_report_is_rejected_before_render(key, value):
    package, report = private_fixture()
    report[key] = value
    with pytest.raises(ValueError):
        render_review_html(package, report)

def test_changed_source_is_rejected_before_render():
    package, report = private_fixture()
    changed = copy.deepcopy(package)
    changed["manifest"]["statement"] += "\nDifferent statement."
    with pytest.raises(ValueError):
        render_review_html(changed, report)
