"""R5 understanding survey: import statements, then run understanding only.

Same model and settings as the journeys (understand(..., attempts=3,
wall_seconds=170) with qwen2.5-coder:7b). No oracle, no legality checker: a
`draft_validated` here means the compiler found no blocker and every published
sample parses; it is not a verified domain.

    python tools/r5_survey.py import --selection D:\\icips-dynamic-runs\\r5\\selection.json --cache D:\\icips-dynamic-runs\\sources-r5
    python tools/r5_survey.py understand --selection ... --cache ... --output D:\\icips-dynamic-runs\\r5-understand-base --group DEV
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend" / "src"), str(ROOT / "tools")]


def selection(path, group=None, only=None):
    items = json.loads(path.read_text(encoding="utf-8"))["problems"]
    return [p for p in items if (group is None or p["group"] == group) and (not only or p["id"] in only)]


def do_import(args):
    from algoxray.v4_intake import prepare_problem
    args.cache.mkdir(parents=True, exist_ok=True)
    failed = {}
    for p in selection(args.selection, args.group, args.only):
        path = args.cache / (p["id"] + ".json")
        if path.exists():
            continue
        try:
            d = prepare_problem("codeforces", url=p["url"])
            path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            print("imported", p["id"], len(d.get("samples", [])), "samples", flush=True)
        except Exception as exc:
            failed[p["id"]] = type(exc).__name__ + ": " + str(exc)[:300]
            print("import failed", p["id"], failed[p["id"]][:160], flush=True)
        time.sleep(args.delay)
    (args.cache / "_import_failures.json").write_text(json.dumps(failed, indent=1, ensure_ascii=False), encoding="utf-8")


def do_understand(args):
    from algoxray.problem_engine_v3 import understand, CompileError
    from verify_dynamic_journey import SerialModel
    SerialModel.model, SerialModel.consent, SerialModel.min_interval = args.model, args.cloud_consent, args.min_interval
    args.output.mkdir(parents=True, exist_ok=True)
    for p in selection(args.selection, args.group, args.only):
        out = args.output / (p["id"] + ".json")
        if out.exists() and not args.again:
            continue
        src = args.cache / (p["id"] + ".json")
        row = {"id": p["id"], "group": p["group"], "rating": p["rating"], "tags": p["tags"], "url": p["url"]}
        if not src.exists():
            row.update(status="not_imported")
            out.write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
            continue
        d = json.loads(src.read_text(encoding="utf-8"))
        row["formula_images"] = "formula image not transcribed" in d["statement"]
        row["samples"] = len(d.get("samples", []))
        model = SerialModel()
        start = time.monotonic()
        try:
            draft = understand(d["statement"], d["intake"], model, attempts=3, wall_seconds=170)
            c = draft["compiler"]
            row.update(status=c["status"], blockers=c["blockers"], history=c.get("history"),
                       canonicalization=c.get("canonicalization"), manifest=draft["manifest"],
                       unmapped=(c.get("clause_coverage") or {}).get("unmapped"))
        except CompileError as exc:
            row.update(status="authoring_failed", code=exc.code, error=str(exc)[:600])
        except Exception as exc:  # report, never hide
            row.update(status="error", error=type(exc).__name__ + ": " + str(exc)[:600])
        row["seconds"] = round(time.monotonic() - start, 1)
        row["model_calls"] = model.calls
        out.write_text(json.dumps(row, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(p["id"], p["group"], row["status"], row.get("code", ""), str(row.get("blockers") or row.get("error") or "")[:140]
              .encode("ascii", "backslashreplace").decode(), flush=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("step", choices=["import", "understand"])
    a.add_argument("--selection", type=Path, required=True)
    a.add_argument("--cache", type=Path, required=True)
    a.add_argument("--output", type=Path)
    a.add_argument("--group", choices=["DEV", "H3"])
    a.add_argument("--only", nargs="*")
    a.add_argument("--model", default="qwen2.5-coder:7b")
    a.add_argument("--delay", type=float, default=4.0)
    a.add_argument("--again", action="store_true")
    a.add_argument("--cloud-consent", action="store_true", help="Owner consent to send statements and samples to a cloud model")
    a.add_argument("--min-interval", type=float, default=0.0, help="Seconds between model calls (provider rate limits)")
    args = a.parse_args()
    (do_import if args.step == "import" else do_understand)(args)


if __name__ == "__main__":
    main()
