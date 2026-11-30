"""Re-import cached Codeforces pages with the current importer (step 3.3).

Reads the saved page <pages>/<id>.html (or <cache>/<id>.html), runs the current
parser and intake, and writes <out>/<id>.json. With --fetch, a missing page is
downloaded once from its public Codeforces URL into <pages> first; otherwise
problems without a saved page are copied unchanged. With --transcribe,
operator-typed formula text from a
JSON file {id: [text, ...]} replaces the untranscribed formula marks, and the
row records that the text was supplied by the operator.
"""
import argparse
import json
import shutil
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "src"))

from algoxray.v4_authoring import parse_problem  # noqa: E402
from algoxray.v4_intake import prepare_problem, transcribe_formulas, untranscribed_formulas  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--pages", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--transcribe", type=Path)
    a = p.parse_args()
    texts = json.loads(a.transcribe.read_text(encoding="utf-8-sig")) if a.transcribe else {}
    a.out.mkdir(parents=True, exist_ok=True)
    pages = a.pages or a.cache
    pages.mkdir(parents=True, exist_ok=True)
    report = {}
    for old in sorted(a.cache.glob("*.json")):
        pid = old.stem
        before = json.loads(old.read_text(encoding="utf-8"))
        page = pages / (pid + ".html")
        if not page.exists() and (a.cache / page.name).exists():
            shutil.copyfile(a.cache / page.name, page)
        if not page.exists() and a.fetch:
            req = urllib.request.Request(before["source_url"], headers={"User-Agent": "AlgoXRay/0.4 (manual public problem import)", "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=15) as r:
                page.write_bytes(r.read(2 * 1024 * 1024))
            time.sleep(2)
        if not page.exists():
            shutil.copyfile(old, a.out / old.name)
            report[pid] = {"reimported": False}
            continue
        html = page.read_text(encoding="utf-8", errors="replace")
        d = prepare_problem("codeforces", url=before["source_url"], importer=lambda url: parse_problem(html, url))
        row = {"reimported": True, "statement_changed": d["statement"] != before["statement"],
               "untranscribed": untranscribed_formulas(d["statement"])}
        if pid in texts and row["untranscribed"]:
            d = transcribe_formulas(d, texts[pid])
            row["operator_transcribed"] = texts[pid]
        (a.out / old.name).write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        report[pid] = row
    (a.out / "reimport_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
