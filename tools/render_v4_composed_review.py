"""Render a verified private package/report pair as a local, offline HTML file."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
from algoxray.v4_composed_review_browser import render_review_html

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("Output must be an HTML file")
    if args.output.resolve() in {args.package.resolve(), args.review.resolve()}:
        parser.error("Output must not overwrite the source package or report")
    package = json.loads(args.package.read_text(encoding="utf-8"))
    report = json.loads(args.review.read_text(encoding="utf-8"))
    page = render_review_html(package, report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Do not overwrite a prior report, even if the new input is valid.
    with args.output.open("x", encoding="utf-8") as handle:
        handle.write(page)
    print(args.output.resolve())

if __name__ == "__main__":
    main()
