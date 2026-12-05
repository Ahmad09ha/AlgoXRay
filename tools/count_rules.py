"""Rule counter (COMPLEXITY_AUDIT_AR.md, cleanup step 1). Read-only, no model calls.

Replays model responses recorded by earlier journey runs through the current
understanding compiler and counts, for every decision point in the
statement-reading modules, on how many distinct problems it fired.

A decision point ("site") is:
  - the test of an `if`, a conditional expression or a comprehension filter
    (fired = the test was true), or
  - a regular-expression search/match/fullmatch/findall/finditer call
    (fired = it found something).

Nothing on disk changes. The target modules are instrumented in memory at
import time and no bytecode is written, so engine_revision, the published
packages and the differential fingerprints are unaffected.

    python tools/count_rules.py --runs D:\\icips-dynamic-runs --output results\\rule-counter
"""
import argparse
import ast
import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import re
import sys
import time
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "backend" / "src"
TARGETS = ("problem_engine_v3", "problem_engine_source", "v4_draft_review",
           "v4_clause_coverage", "v4_auto_cite", "v4_intake")
REGEX_METHODS = ("search", "match", "fullmatch", "findall", "finditer")
sys.dont_write_bytecode = True

SITES = {}
HITS = defaultdict(set)
CTX = {"key": None}


def _hit(site):
    if CTX["key"] is not None:
        HITS[site].add(CTX["key"])


def __rc_test__(site, value):
    if value:
        _hit(site)
    return value


def __rc_iter__(site, iterator):
    for item in iterator:
        _hit(site)
        yield item


def _words(nodes):
    texts = [c.value for n in nodes if n is not None for c in ast.walk(n)
             if isinstance(c, ast.Constant) and isinstance(c.value, str)]
    return max((len(re.findall(r"[A-Za-z]{3,}", t)) for t in texts), default=0)


def _module_patterns(tree):
    found = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == "compile"
                and isinstance(node.value.func.value, ast.Name) and node.value.func.value.id == "re"
                and node.value.args):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    found[target.id] = node.value.args[0]
    return found


PATTERNS = {}


class Instrument(ast.NodeTransformer):
    def __init__(self, module, source):
        self.module, self.source, self.scope = module, source, []

    def _site(self, node, kind, text_nodes, code_node=None):
        sid = "%s:%d:%d:%s" % (self.module, node.lineno, node.col_offset, kind)
        segment = ast.get_source_segment(self.source, code_node or node) or ""
        SITES[sid] = {"module": self.module, "line": node.lineno, "kind": kind,
                      "function": ".".join(self.scope) or "<module>",
                      "code": " ".join(segment.split())[:220], "text": _words(text_nodes) >= 3}
        return sid

    @staticmethod
    def _wrap(name, sid, value):
        return ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=[ast.Constant(sid), value], keywords=[])

    def visit_FunctionDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()
        return node

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef

    def visit_If(self, node):
        sid = self._site(node, "if", [node.test], node.test)
        self.generic_visit(node)
        node.test = self._wrap("__rc_test__", sid, node.test)
        return node

    def visit_IfExp(self, node):
        sid = self._site(node, "ifexp", [node.test], node.test)
        self.generic_visit(node)
        node.test = self._wrap("__rc_test__", sid, node.test)
        return node

    def visit_comprehension(self, node):
        sids = [self._site(cond, "filter", [cond]) for cond in node.ifs]
        self.generic_visit(node)
        node.ifs = [self._wrap("__rc_test__", sid, cond) for sid, cond in zip(sids, node.ifs)]
        return node

    def visit_Call(self, node):
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr in REGEX_METHODS and isinstance(func.value, ast.Name)):
            self.generic_visit(node)
            return node
        name = func.value.id
        if name == "re":
            text = node.args[0] if node.args else None
        elif name in PATTERNS:
            text = PATTERNS[name]
        else:
            self.generic_visit(node)
            return node
        sid = self._site(node, "re", [text])
        self.generic_visit(node)
        return self._wrap("__rc_iter__" if func.attr == "finditer" else "__rc_test__", sid, node)


class Loader(importlib.machinery.SourceFileLoader):
    def get_code(self, fullname):
        path = self.get_filename(fullname)
        source = self.get_data(path).decode("utf-8")
        tree = Instrument(fullname.rsplit(".", 1)[1], source).visit(ast.parse(source, path))
        ast.fix_missing_locations(tree)
        return compile(tree, path, "exec", dont_inherit=True)

    def exec_module(self, module):
        module.__dict__.update(__rc_test__=__rc_test__, __rc_iter__=__rc_iter__)
        super().exec_module(module)


class Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if not fullname.startswith("algoxray.") or fullname.rsplit(".", 1)[1] not in TARGETS:
            return None
        file = SRC / "algoxray" / (fullname.rsplit(".", 1)[1] + ".py")
        return importlib.util.spec_from_file_location(fullname, file, loader=Loader(fullname, str(file)))


def install():
    for name in TARGETS:
        file = SRC / "algoxray" / (name + ".py")
        if file.exists():
            PATTERNS.update(_module_patterns(ast.parse(file.read_text(encoding="utf-8"))))
    sys.meta_path.insert(0, Finder())
    sys.path.insert(0, str(SRC))


def recognizers():
    tree = ast.parse((SRC / "algoxray" / "problem_engine_v3.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "source_candidate":
            for inner in ast.walk(node):
                if isinstance(inner, ast.For) and isinstance(inner.iter, ast.Tuple):
                    return [e.id for e in inner.iter.elts if isinstance(e, ast.Name)]
    return []


def load_sources(runs):
    index = {}
    for folder in sorted(p for p in runs.glob("sources*") if p.is_dir()):
        for file in folder.glob("*.json"):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if isinstance(data, dict) and data.get("statement"):
                index[(folder.name, file.stem)] = data
    return index


PREFERRED = (("heldout2", "sources-heldout2"), ("heldout", "sources-heldout"), ("r2", "sources-r2"),
             ("de15", "sources-de15"), ("-33", "sources-33"), ("-35", "sources-35"))


def pick(run_name, pid, index):
    order = [src for tag, src in PREFERRED if tag in run_name] + ["sources"]
    order += sorted({folder for folder, _ in index} - set(order))
    for folder in order:
        if (folder, pid) in index:
            return folder, index[(folder, pid)]
    return None, None


def records(runs):
    for file in sorted(runs.rglob("*.json")):
        if file.name == "report.json" or any(part.startswith("sources") for part in file.relative_to(runs).parts):
            continue
        try:
            row = json.loads(file.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(row, dict) and row.get("id") and isinstance(row.get("model_calls"), list):
            yield file.relative_to(runs).parts[0], row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=0, help="stop after this many replays (smoke test)")
    args = parser.parse_args()
    install()
    from algoxray import problem_engine_v3 as engine

    index = load_sources(args.runs)
    group = {}
    for folder, pid in index:
        label = "H2" if folder == "sources-heldout2" else "H1" if folder == "sources-heldout" else None
        if label:
            group[pid] = label
    stats = Counter()
    statuses = Counter()
    candidates = {}
    seen = set()
    started = time.time()

    names = recognizers()
    matched = defaultdict(set)
    for (folder, pid), data in sorted(index.items()):
        CTX["key"] = pid
        for name in names:
            try:
                if getattr(engine, name)(data["statement"], {}):
                    matched[name].add(pid)
            except Exception:
                pass
    CTX["key"] = None

    for run_name, row in records(args.runs):
        pid = row["id"]
        folder, data = pick(run_name, pid, index)
        if data is None:
            stats["no_source"] += 1
            continue
        statement, intake = data["statement"], data.get("intake")
        for call in row["model_calls"]:
            stats["calls"] += 1
            try:
                response = json.loads(call.get("response") or "")
            except (TypeError, ValueError):
                stats["unparsed"] += 1
                continue
            if not isinstance(response, dict):
                stats["unparsed"] += 1
                continue
            if "rows" in response:
                ir = response
            elif call.get("task") == "review_source_contract" or set(response) <= {"output", "unresolved"}:
                key = hashlib.sha256(statement.encode()).hexdigest()
                if key not in candidates:
                    CTX["key"] = pid
                    candidates[key] = engine.source_candidate(statement)
                    CTX["key"] = None
                if not candidates[key]:
                    stats["review_without_candidate"] += 1
                    continue
                ir = {**deepcopy(candidates[key]), "output": response.get("output"), "unresolved": response.get("unresolved", [])}
            else:
                stats["other_task"] += 1
                continue
            identity = hashlib.sha256((pid + "\0" + statement + "\0" + json.dumps(ir, sort_keys=True, default=str)).encode()).hexdigest()
            if identity in seen:
                stats["duplicate"] += 1
                continue
            seen.add(identity)
            CTX["key"] = pid
            try:
                compiled = engine.compile_ir(statement, ir, intake)
                statuses[compiled["compiler"]["status"]] += 1
            except Exception as exc:
                statuses["rejected:" + str(getattr(exc, "code", type(exc).__name__))] += 1
            finally:
                CTX["key"] = None
            stats["replayed"] += 1
            if stats["replayed"] % 25 == 0:
                print("replayed", stats["replayed"], "in %.0fs" % (time.time() - started), flush=True)
            if args.limit and stats["replayed"] >= args.limit:
                break
        if args.limit and stats["replayed"] >= args.limit:
            break

    problems = sorted({k for hits in HITS.values() for k in hits} | {pid for _, pid in index})
    sites = []
    for sid, meta in SITES.items():
        hit = sorted(HITS.get(sid, ()))
        sites.append({"id": sid, **meta, "problems": len(hit), "hits": hit,
                      "by_group": dict(Counter(group.get(p, "DEV") for p in hit))})
    args.output.mkdir(parents=True, exist_ok=True)
    result = {"stats": dict(stats), "statuses": dict(statuses), "problems": len(problems),
              "groups": dict(Counter(group.get(p, "DEV") for p in problems)),
              "recognizers": {name: sorted(matched.get(name, ())) for name in names},
              "seconds": round(time.time() - started, 1), "sites": sites}
    (args.output / "rule_hits.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("stats", "statuses", "problems", "groups", "seconds")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
