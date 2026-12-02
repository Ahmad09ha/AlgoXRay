"""Verified single-edit repair search for hints (DE-23).

Many small edits of the student's own program are screened together in one
isolated worker call against the failing input and the reference's output.
Only edits that make the witness pass are kept, ranked by the trace, and the
best few are replayed through the normal analysis (the same probe the model's
suggestion uses). An edit that passes there becomes a hint with authority
"witness_verified": the fault line and a concrete change, without a model.

Screening is a guest observation used for ranking only; it never produces a
verdict. The replay through the normal analysis is what verifies.
"""
import ast
import copy
import hashlib
import json

from .v4_preparation import mutation_candidates

MAX_SOURCE = 16000
MAX_CANDIDATES = 1400
SCREEN_SECONDS = 3.0
SCREEN_CALLS = 8
VERIFY = 3
MAX_EXTRA = 20
LOCATE = 5
COMPARE = (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)
ARITH = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod, ast.BitXor, ast.BitOr, ast.BitAnd)
FAMILY_ORDER = ("comparison", "comparison_any", "loop_bound", "index", "offset", "literal",
                "arithmetic", "arithmetic_any", "aggregation", "aggregation_omission", "call_swap",
                "swap_operands", "wrap_abs", "insert_operation", "boolean", "condition", "not_toggle", "membership_position",
                "literal_set", "name_swap", "delete_statement")

# Constant program; candidate sources and cases arrive as data on stdin.
SCREEN_SOURCE = r'''
import io, json, sys, time
req = json.loads(sys.stdin.read())
cases = req["cases"]
budget = float(req["seconds"])
started = time.monotonic()
class Stop(Exception):
    pass
class Capture(io.StringIO):
    def write(self, s):
        if self.tell() + len(s) > 65536:
            raise Stop()
        return super().write(s)
def run(code, text, limit):
    deadline = time.monotonic() + limit
    def tracer(frame, event, arg):
        if frame.f_code.co_filename != "candidate.py":
            return None
        if time.monotonic() > deadline:
            raise Stop()
        return tracer
    out = Capture()
    saved_in, saved_out = sys.stdin, sys.stdout
    try:
        sys.stdin = io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="utf-8", newline=None)
        sys.stdout = out
        sys.settrace(tracer)
        exec(code, {"__name__": "__main__", "__file__": "candidate.py"})
    except SystemExit as exc:
        if exc.code not in (None, 0):
            return None
    except BaseException:
        return None
    finally:
        sys.settrace(None)
        sys.stdin, sys.stdout = saved_in, saved_out
    return out.getvalue()
_set_limit = sys.setrecursionlimit
sys.setrecursionlimit = lambda value: _set_limit(min(int(value), 4000))
passed = []
witness = []
done = 0
for index, source in enumerate(req["sources"]):
    if time.monotonic() - started > budget * 0.8:
        break
    done += 1
    try:
        code = compile(source, "candidate.py", "exec")
    except BaseException:
        continue
    ok = True
    for number, case in enumerate(cases):
        left = budget * 0.8 - (time.monotonic() - started)
        got = run(code, case["stdin"], max(0.02, min(0.25, left)))
        if got is None or got.split() != case["expected"].split():
            ok = False
            break
        if number == 0:
            witness.append(index)
    if ok:
        passed.append(index)
print(json.dumps({"v": 1, "done": done, "pass": passed, "witness": witness}, separators=(",", ":")))
'''


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


_OUTPUT_METHODS = ("write", "writelines")
_FORMAT_CALLS = ("str", "repr", "format", "join", "map", "list", "tuple", "int", "float")


def _is_output(stmt):
    """A statement that only writes output: print(...) or sys.stdout.write(...)."""
    if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
        return False
    func = stmt.value.func
    return (isinstance(func, ast.Name) and func.id == "print") or (isinstance(func, ast.Attribute) and func.attr in _OUTPUT_METHODS)


def output_lines(source):
    """DE-27: {line: pure} for one-line output statements. A pure one computes nothing
    itself (it prints names, constants, formatting or a call result), so a wrong value
    there was computed on another line."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, TypeError):
        return {}
    own = {f.name for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    out = {}
    for stmt in ast.walk(tree):
        if _is_output(stmt) and getattr(stmt, "end_lineno", stmt.lineno) == stmt.lineno:
            computes = any(isinstance(n, (ast.BinOp, ast.Compare, ast.BoolOp, ast.IfExp, ast.UnaryOp)) for n in ast.walk(stmt))
            # A call computes unless it only formats (str, join, map ...) or is the program's own
            # function (its value is computed inside it): print(len(a)) computes, print(ans) does not.
            for n in ast.walk(stmt):
                if isinstance(n, ast.Call) and n is not stmt.value:
                    name = n.func.id if isinstance(n.func, ast.Name) else n.func.attr if isinstance(n.func, ast.Attribute) else None
                    computes = computes or not (name in _FORMAT_CALLS or name in own)
            out[stmt.lineno] = not computes
    return out


def value_source(source, events, line):
    """DE-27: the line that last gave a value printed on `line`: an assignment of a printed
    name, or a return of a function the print calls. The executed one closest before the
    print wins. None when nothing in the program gives that value."""
    import builtins
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, TypeError):
        return None
    stmt = next((s for s in ast.walk(tree) if _is_output(s) and s.lineno == line), None)
    if stmt is None:
        return None
    funcs = {f.name: f for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    called = {n.func.id for n in ast.walk(stmt) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in funcs}
    names = {n.id for n in ast.walk(stmt) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} - set(funcs) - set(dir(builtins))
    lines = set()
    for s in ast.walk(tree):
        if isinstance(s, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.For, ast.AsyncFor)):
            targets = s.targets if isinstance(s, ast.Assign) else [s.target]
            if any(isinstance(n, ast.Name) and n.id in names for t in targets for n in ast.walk(t)):
                lines.add(s.lineno)
    for name in called:
        lines |= {r.lineno for r in ast.walk(funcs[name]) if isinstance(r, ast.Return) and r.value is not None}
    lines.discard(line)
    if not lines:
        return None
    executed = [e.get("line") for e in events or () if type(e) is dict]
    last_print = max((i for i, x in enumerate(executed) if x == line), default=len(executed))
    for x in reversed(executed[:last_print]):
        if x in lines:
            return x
    before = [x for x in lines if x < line]
    return max(before) if before else None


def _compensates(candidate, outputs):
    """An edit of a line that only prints (print(x) -> print(x + 1)) changes the shown value,
    not how it was computed. Swapping the printed variable is a real edit of that line."""
    return bool(outputs.get(candidate.get("line"))) and candidate.get("family") != "name_swap"


def _value_located(source, events, compensating):
    printed = compensating[0]["line"]
    line = value_source(source, events, printed)
    if line is None:
        return None
    return {"line": line, "family": "value_source", "printed_line": printed, "support": len(compensating),
            "of": len(compensating), "witness_fixes": len(compensating), "compensation": compensating[0]["change"]}


def _in_parent(nodes, parents, node, replacement, family, label, out):
    parent = parents.get(id(node))
    if parent is None:
        return
    for field, value in ast.iter_fields(parent):
        if value is node:
            out.append((nodes.index(parent), field, None, replacement, family, label))
        elif isinstance(value, list) and any(v is node for v in value):
            out.append((nodes.index(parent), field, next(i for i, v in enumerate(value) if v is node), replacement, family, label))


STRINGY = ("strip", "rstrip", "lstrip")
NO_OFFSET_CALLS = ("input", "int", "map", "str", "list", "float", "len", "sorted", "set", "tuple", "open")


def _edits(tree):
    """(node index, attribute, slot, replacement, family, label) for extra edit families."""
    nodes = list(ast.walk(tree))
    parents = {id(child): parent for parent in nodes for child in ast.iter_child_nodes(parent)}
    out = []
    for index, node in enumerate(nodes):
        if isinstance(node, ast.Compare):
            for slot, op in enumerate(node.ops):
                if type(op) in COMPARE:
                    for other in COMPARE:
                        if other is not type(op):
                            out.append((index, "ops", slot, other(), "comparison_any", type(op).__name__ + "_to_" + other.__name__))
        if isinstance(node, (ast.BinOp, ast.AugAssign)) and type(node.op) in ARITH:
            for other in ARITH:
                if other is not type(node.op):
                    out.append((index, "op", None, other(), "arithmetic_any", type(node.op).__name__ + "_to_" + other.__name__))
        if isinstance(node, (ast.If, ast.While, ast.IfExp)):
            test = node.test
            if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                out.append((index, "test", None, copy.deepcopy(test.operand), "not_toggle", "remove_not"))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            parent = parents.get(id(node))
            if parent is not None and not isinstance(parent, (ast.If, ast.While, ast.IfExp)):
                for field, value in ast.iter_fields(parent):
                    if value is node:
                        out.append((nodes.index(parent), field, None, copy.deepcopy(node.operand), "not_toggle", "remove_not"))
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.value, (ast.Name, ast.Subscript, ast.Compare)):
            out.append((index, "value", None, ast.UnaryOp(op=ast.Not(), operand=copy.deepcopy(node.value)), "not_toggle", "add_not"))
        if isinstance(node, ast.BoolOp) and len(node.values) >= 2:
            for drop in range(len(node.values)):
                rest = [copy.deepcopy(v) for i, v in enumerate(node.values) if i != drop]
                replacement = rest[0] if len(rest) == 1 else ast.BoolOp(op=copy.deepcopy(node.op), values=rest)
                parent = parents.get(id(node))
                if parent is not None:
                    for field, value in ast.iter_fields(parent):
                        if value is node:
                            out.append((nodes.index(parent), field, None, replacement, "boolean", "drop_operand_" + str(drop)))
                        elif isinstance(value, list) and any(v is node for v in value):
                            out.append((nodes.index(parent), field, next(i for i, v in enumerate(value) if v is node),
                                        replacement, "boolean", "drop_operand_" + str(drop)))
        if isinstance(node, ast.Constant) and type(node.value) is int and -100 <= node.value <= 100:
            for value in (0, 1, -1, 2):
                if value != node.value and abs(value - node.value) != 1:
                    out.append((index, "value", None, value, "literal_set", "literal_to_" + str(value)))
        # Swapped operands of a non-commutative operation or a comparison.
        if isinstance(node, ast.BinOp) and type(node.op) in (ast.Sub, ast.FloorDiv, ast.Div, ast.Mod, ast.Pow):
            swapped = ast.BinOp(left=copy.deepcopy(node.right), op=copy.deepcopy(node.op), right=copy.deepcopy(node.left))
            parent = parents.get(id(node))
            if parent is not None:
                for field, value in ast.iter_fields(parent):
                    if value is node:
                        out.append((nodes.index(parent), field, None, swapped, "swap_operands", "swap_operands"))
                    elif isinstance(value, list) and any(v is node for v in value):
                        out.append((nodes.index(parent), field, next(i for i, v in enumerate(value) if v is node),
                                    swapped, "swap_operands", "swap_operands"))
            if isinstance(node.op, ast.Sub):
                wrapped = ast.Call(func=ast.Name(id="abs", ctx=ast.Load()), args=[copy.deepcopy(node)], keywords=[])
                if parent is not None:
                    for field, value in ast.iter_fields(parent):
                        if value is node:
                            out.append((nodes.index(parent), field, None, wrapped, "wrap_abs", "wrap_abs"))
                        elif isinstance(value, list) and any(v is node for v in value):
                            out.append((nodes.index(parent), field, next(i for i, v in enumerate(value) if v is node),
                                        wrapped, "wrap_abs", "wrap_abs"))
        # Sibling functions and methods that differ by one rule.
        pairs = {"bisect_left": "bisect_right", "bisect_right": "bisect_left", "floor": "ceil", "ceil": "floor",
                 "any": "all", "all": "any", "lower": "upper", "upper": "lower", "find": "rfind", "rfind": "find",
                 "index": "rindex", "rindex": "index", "startswith": "endswith", "endswith": "startswith",
                 "append": "appendleft", "pop": "popleft", "popleft": "pop", "isupper": "islower", "islower": "isupper"}
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in pairs:
                out.append((nodes.index(node.func), "id", None, pairs[node.func.id], "call_swap", node.func.id + "_to_" + pairs[node.func.id]))
            if isinstance(node.func, ast.Attribute) and node.func.attr in pairs:
                out.append((nodes.index(node.func), "attr", None, pairs[node.func.attr], "call_swap", node.func.attr + "_to_" + pairs[node.func.attr]))
            if isinstance(node.func, ast.Name) and node.func.id == "abs" and len(node.args) == 1:
                parent = parents.get(id(node))
                if parent is not None:
                    for field, value in ast.iter_fields(parent):
                        if value is node:
                            out.append((nodes.index(parent), field, None, copy.deepcopy(node.args[0]), "wrap_abs", "unwrap_abs"))
        # Sort order: add, drop or flip reverse=True on sorted(...) and .sort(...).
        if isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == "sorted") or
                                           (isinstance(node.func, ast.Attribute) and node.func.attr == "sort")):
            keywords = [k for k in node.keywords if k.arg != "reverse"]
            flipped = ast.Call(func=copy.deepcopy(node.func), args=copy.deepcopy(node.args),
                               keywords=copy.deepcopy(keywords) + ([] if len(keywords) < len(node.keywords) else
                                                                   [ast.keyword(arg="reverse", value=ast.Constant(True))]))
            _in_parent(nodes, parents, node, flipped, "call_swap", "toggle_reverse", out)
        # A missing sort of the values that were read (input().split(...) -> sorted(input().split(...))).
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "split":
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id == "sorted"):
                wrapped = ast.Call(func=ast.Name(id="sorted", ctx=ast.Load()), args=[copy.deepcopy(node)], keywords=[])
                _in_parent(nodes, parents, node, wrapped, "insert_operation", "insert_sorted", out)
        # Negative literals are UnaryOp(-, constant) in the tree.
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) \
                and type(node.operand.value) is int and node.operand.value <= 100:
            parent = parents.get(id(node))
            if parent is not None:
                for value in (0, 1, 2, -node.operand.value + 1, -node.operand.value - 1):
                    replacement = ast.Constant(value) if value >= 0 else ast.UnaryOp(op=ast.USub(), operand=ast.Constant(-value))
                    for field, current in ast.iter_fields(parent):
                        if current is node:
                            out.append((nodes.index(parent), field, None, replacement, "literal_set", "negative_literal_to_" + str(value)))
                        elif isinstance(current, list) and any(v is node for v in current):
                            out.append((nodes.index(parent), field, next(i for i, v in enumerate(current) if v is node),
                                        replacement, "literal_set", "negative_literal_to_" + str(value)))
        # Expression offsets where off-by-one mistakes live.
        targets = []
        if isinstance(node, ast.Compare):
            targets += [("left", None, node.left)] + [("comparators", i, c) for i, c in enumerate(node.comparators)]
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in NO_OFFSET_CALLS) and \
                not (isinstance(node.func, ast.Attribute) and node.func.attr in ("split", "join", "strip", "readline")):
            targets += [("args", i, a) for i, a in enumerate(node.args) if not isinstance(a, ast.Starred)]
        # A missing case conversion of the line that was read (input().strip() -> input().strip().lower()).
        if isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == "input") or
                                           (isinstance(node.func, ast.Attribute) and node.func.attr in STRINGY)):
            parent = parents.get(id(node))
            if not (isinstance(parent, ast.Attribute) and parent.value is node):
                for method in ("lower", "upper"):
                    wrapped = ast.Call(func=ast.Attribute(value=copy.deepcopy(node), attr=method, ctx=ast.Load()), args=[], keywords=[])
                    _in_parent(nodes, parents, node, wrapped, "insert_operation", "insert_" + method, out)
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.Return)) and node.value is not None:
            targets.append(("value", None, node.value))
        statement_names = sorted({n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)})[:6]
        for attr, slot, expr in targets:
            if isinstance(expr, (ast.Name, ast.Subscript, ast.Call, ast.BinOp, ast.Constant, ast.Attribute)) and \
                    not (isinstance(expr, ast.Constant) and type(expr.value) is not int):
                for op, label in ((ast.Add(), "plus_one"), (ast.Sub(), "minus_one")):
                    out.append((index, attr, slot, ast.BinOp(left=copy.deepcopy(expr), op=op, right=ast.Constant(1)),
                                "offset", "expression_" + label))
                for op, value, label in ((ast.Mult(), 2, "times_two"), (ast.FloorDiv(), 2, "half"), (ast.Pow(), 2, "squared")):
                    out.append((index, attr, slot, ast.BinOp(left=copy.deepcopy(expr), op=op, right=ast.Constant(value)),
                                "insert_operation", "expression_" + label))
                for name in statement_names:
                    if not (isinstance(expr, ast.Name) and expr.id == name):
                        out.append((index, attr, slot, ast.BinOp(left=copy.deepcopy(expr), op=ast.Mod(), right=ast.Name(id=name, ctx=ast.Load())),
                                    "insert_operation", "expression_mod_" + name))
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.Break, ast.Continue)) or \
                (isinstance(node, ast.Expr) and not (isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                                                     and node.value.func.id == "print")):
            out.append((index, None, None, None, "delete_statement", "delete_statement"))
    scopes = [n for n in nodes if isinstance(n, (ast.Module, ast.FunctionDef))]
    for scope in scopes:
        inner = [n for n in ast.walk(scope) if not (n is not scope and isinstance(n, ast.FunctionDef))]
        stored = sorted({n.id for n in inner if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} |
                        ({a.arg for a in scope.args.args} if isinstance(scope, ast.FunctionDef) else set()))
        if not 2 <= len(stored) <= 16:
            continue
        for n in inner:
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in stored:
                for other in stored:
                    if other != n.id:
                        out.append((nodes.index(n), "id", None, other, "name_swap", n.id + "_to_" + other))
    return nodes, out


def repair_candidates(source, limit=MAX_CANDIDATES):
    """Distinct single-edit variants of the student's program, each tagged with its source line."""
    if not isinstance(source, str) or not source.strip() or len(source.encode("utf-8")) > MAX_SOURCE:
        return []
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    original = _sha(ast.unparse(tree) + "\n")
    seen = {original}
    result = []
    for item in mutation_candidates(source, min(limit, 160)):
        if item["id"] not in seen:
            seen.add(item["id"])
            result.append({**item})
    nodes, edits = _edits(tree)
    for index, attr, slot, replacement, family, label in edits:
        if len(result) >= limit:
            break
        changed = copy.deepcopy(tree)
        target = list(ast.walk(changed))[index]
        try:
            if family == "delete_statement":
                class Drop(ast.NodeTransformer):
                    def visit(self, node):
                        return ast.Pass() if node is target else self.generic_visit(node)
                changed = Drop().visit(changed)
            elif slot is None:
                setattr(target, attr, copy.deepcopy(replacement) if isinstance(replacement, ast.AST) else replacement)
            else:
                getattr(target, attr)[slot] = copy.deepcopy(replacement)
            text = ast.unparse(ast.fix_missing_locations(changed)) + "\n"
            compile(text, "<repair-candidate>", "exec")
        except (SyntaxError, ValueError, TypeError, RecursionError, AttributeError, IndexError):
            continue
        identity = _sha(text)
        if identity in seen or len(text.encode("utf-8")) > MAX_SOURCE:
            continue
        seen.add(identity)
        result.append({"id": identity, "source": text, "line": getattr(nodes[index], "lineno", None),
                       "change": label, "family": family, "status": "UNRESOLVED", "witness": None})
    return [r for r in result if r.get("line")]


def rank(candidates, events):
    executed = {e.get("line") for e in events if e.get("kind") == "line"}
    order = {family: i for i, family in enumerate(FAMILY_ORDER)}
    return sorted(candidates, key=lambda c: (c["line"] not in executed if executed else False,
                                             order.get(c.get("family"), len(order)), c["line"]))


def screen_request(sources, cases, seconds=SCREEN_SECONDS):
    return json.dumps({"sources": sources, "cases": cases, "seconds": seconds}, ensure_ascii=True)


def read_screen(result, offered):
    if type(result) is not dict or result.get("status") != "ok" or type(result.get("stdout")) is not str:
        return None
    try:
        data = json.loads(result["stdout"])
    except ValueError:
        return None
    if type(data) is not dict or data.get("v") != 1 or type(data.get("done")) is not int or type(data.get("pass")) is not list:
        return None
    if not 0 <= data["done"] <= offered or not all(type(i) is int and 0 <= i < data["done"] for i in data["pass"]):
        return None
    witness = data.get("witness", [])
    if type(witness) is not list or not all(type(i) is int and 0 <= i < data["done"] for i in witness):
        return None
    data["witness"] = witness
    return data


def isolated_screen(run=None, image=None):
    """A screen function backed by the isolated worker (Docker)."""
    def screen(sources, cases):
        from .v4_isolation import execute_stdio, configured_image
        execute = run or execute_stdio
        passed, witness, start, calls = [], [], 0, 0
        while start < len(sources) and calls < SCREEN_CALLS:
            batch = sources[start:]
            calls += 1
            result = execute(SCREEN_SOURCE, screen_request(batch, cases), trace_limit=0,
                             mode="benchmark_uninstrumented", seconds=SCREEN_SECONDS, image=image or configured_image())
            data = read_screen(result, len(batch))
            if data is None or data["done"] == 0:
                start += 1  # the first candidate of this batch could not finish: skip it, keep going
                continue
            passed += [start + i for i in data["pass"]]
            witness += [start + i for i in data["witness"]]
            start += data["done"]
        return {"passed": passed, "witness": witness, "screened": start, "calls": calls}
    return screen


def witness_cases(data):
    """The failing input and, when different, the first input, with the reference output."""
    cases = []
    for key in ("witness", "original_witness"):
        w = data.get(key) or {}
        ref = w.get("reference") or {}
        if (w.get("judgment") or {}).get("reference_output_is_example"):
            return []
        expected = ref.get("stdout") if ref.get("status") == "ok" else ref.get("known_expected")
        if isinstance(w.get("stdin"), str) and isinstance(expected, str) and \
                all(c["stdin"] != w["stdin"] for c in cases):
            cases.append({"stdin": w["stdin"], "expected": expected})
    return cases


_PRIVATE_CASES = {}


def remember_cases(analysis_id, cases):
    """Prepared inputs and outputs for one analysis, kept on the server (never sent to the page)."""
    if not isinstance(analysis_id, str) or not cases:
        return
    _PRIVATE_CASES[analysis_id] = list(cases)[:MAX_EXTRA]
    while len(_PRIVATE_CASES) > 32:
        _PRIVATE_CASES.pop(next(iter(_PRIVATE_CASES)))


def cases_for(analysis_id):
    return list(_PRIVATE_CASES.get(analysis_id, ()))


def prepared_cases(artifact, limit=None):
    """Small saved tests of a prepared suite: input and the reference's verified output."""
    rows = sorted((r for r in (artifact or {}).get("tests", []) if len(r.get("stdin", "")) <= 4000),
                  key=lambda r: len(r["stdin"]))
    return [{"stdin": r["stdin"], "expected": r["expected"]} for r in rows[:limit or MAX_EXTRA]]


def search(data, events, probe, screen, verify=VERIFY, extra_cases=()):
    """Return (candidate, report). candidate is set only when the normal replay passed.
    Extra cases (saved tests with verified outputs) only filter the screen: an edit
    that fixes the witness but breaks a saved test is not offered."""
    report = {"status": "not_run", "candidates": 0, "screened": 0, "screen_passed": 0, "verified": []}
    cases = witness_cases(data)
    if cases:
        known = {c["stdin"] for c in cases}
        cases += [c for c in extra_cases if c["stdin"] not in known][:MAX_EXTRA]
        report["cases"] = len(cases)
    if not cases or screen is None:
        report["status"] = "no_expected_output" if not cases else "screen_unavailable"
        return None, report
    candidates = rank(repair_candidates(data.get("student_source", "")), events)
    report["candidates"] = len(candidates)
    if not candidates:
        report["status"] = "no_candidates"
        return None, report
    try:
        observed = screen([c["source"] for c in candidates], cases)
    except Exception as exc:  # the worker is an external system; record and fall back
        report.update(status="screen_unavailable", detail=type(exc).__name__)
        return None, report
    report.update(screened=observed["screened"], screen_calls=observed["calls"],
                  screen_passed=len(observed["passed"]), witness_passed=len(observed.get("witness", ())))
    passing = [candidates[i] for i in sorted(set(observed["passed"]))]
    # DE-27: an edit of a line that only prints is tried after every edit of a line that
    # computes. It stays a valid fix when nothing else passes every known case (a 1-based
    # answer printed 0-based), but it is never preferred over the computation.
    source = data.get("student_source", "")
    outputs = output_lines(source)
    # Several different edits on one line that all pass is stronger evidence than one
    # edit elsewhere: try the best-supported line first (rank order within a line).
    support = {}
    for c in passing:
        support[c["line"]] = support.get(c["line"], 0) + 1
    passing.sort(key=lambda c: (_compensates(c, outputs), -support[c["line"]]))
    for candidate in passing[:verify]:
        outcome = probe(candidate)
        report["verified"].append({"line": candidate["line"], "change": candidate["change"],
                                   "family": candidate["family"], "status": outcome})
        if outcome == "witness_passed":
            report["status"] = "verified"
            return candidate, report
        if outcome == "inconclusive":
            break
    report["status"] = "no_verified_edit" if passing else "no_edit_passed_screen"
    # No single edit fixes every case. Edits that fix the failing input alone still
    # localise the fault: report the line most of the best-ranked ones touch.
    # This is a located line (authority "candidate"), never a verified fix.
    partial = [candidates[i] for i in sorted(set(observed.get("witness", ())) - set(observed["passed"]))]
    # A print tweak that fixes the failing input alone proves nothing (any one wrong answer
    # can be printed right): it points at the line that computed the value instead.
    shown = [c for c in partial if _compensates(c, outputs)]
    partial = [c for c in partial if not _compensates(c, outputs)]
    if shown and not partial:
        located = _value_located(source, events, shown[:LOCATE])
        if located is not None:
            report["located"] = located
    if partial:
        top = partial[:LOCATE]
        lines = {}
        for c in top:
            lines[c["line"]] = lines.get(c["line"], 0) + 1
        best = max(lines, key=lambda line: (lines[line], -next(i for i, c in enumerate(top) if c["line"] == line)))
        chosen = next(c for c in top if c["line"] == best)
        report["located"] = {"line": best, "family": chosen["family"], "support": lines[best], "of": len(top),
                             "witness_fixes": len(partial)}
    return None, report


EXPLAIN = {
    "comparison": "المقارنة هنا تحسم حالة الحد بطريقة مختلفة عن المطلوب: هل يجب شمول المساواة أم استبعادها؟",
    "comparison_any": "المقارنة في هذا السطر لا تطابق ما تطلبه المسألة. راجع اتجاه المقارنة وحالة المساواة.",
    "loop_bound": "راجع حدود الحلقة: هل تمر على كل العناصر المطلوبة، لا أكثر ولا أقل؟",
    "index": "هناك فرق بمقدار واحد في الفهرس. تتبّع أول وآخر قيمة يأخذها الفهرس.",
    "offset": "هناك فرق بمقدار واحد في هذا التعبير. هل تعدّ من الصفر أم من الواحد؟",
    "literal": "القيمة الثابتة في هذا السطر لا تناسب كل الحالات.",
    "literal_set": "القيمة الثابتة في هذا السطر لا تناسب كل الحالات.",
    "arithmetic": "العملية الحسابية في هذا السطر: هل هي العملية الصحيحة؟",
    "arithmetic_any": "العملية الحسابية في هذا السطر: هل هي العملية الصحيحة؟",
    "aggregation": "راجع اختيار الأصغر أو الأكبر في هذا السطر.",
    "aggregation_omission": "راجع أي العناصر تدخل في هذا المجموع.",
    "boolean": "الشرط المركّب هنا يجمع الحالات بطريقة غير صحيحة (و / أو).",
    "condition": "هذا الشرط يبدو معكوساً بالنسبة لما تطلبه المسألة.",
    "not_toggle": "هذا الشرط أو هذه القيمة المنطقية تبدو معكوسة.",
    "membership_position": "راجع موضع البحث في النص: البداية أم النهاية أم أي مكان؟",
    "delete_statement": "هذا السطر يغيّر قيمة لا يجب أن تتغير في هذه الحالة.",
    "insert_operation": "التعبير في هذا السطر ينقصه جزء من الحساب.",
    "swap_operands": "ترتيب الطرفين في هذه العملية مقلوب.",
    "wrap_abs": "راجع الإشارة هنا: هل المطلوب الفرق المطلق؟",
    "call_swap": "الدالة المستعملة هنا قريبة من المطلوبة لكنها ليست هي (مثل bisect_left وbisect_right).",
    "name_swap": "المتغير المستعمل في هذا السطر ليس المتغير المقصود.",
    "value_source": "القيمة تُحسب هنا بشكل خاطئ قبل أن تصل إلى الطباعة.",
}
COMPENSATION = {"expression_plus_one": "زيادة 1", "expression_minus_one": "إنقاص 1", "expression_times_two": "الضرب في 2",
                "expression_half": "القسمة على 2", "expression_squared": "التربيع"}
CATEGORY = {"comparison": "boundary", "comparison_any": "condition", "loop_bound": "loop", "index": "index",
            "offset": "index", "literal": "calculation", "literal_set": "calculation", "arithmetic": "calculation",
            "arithmetic_any": "calculation", "aggregation": "calculation", "aggregation_omission": "calculation",
            "boolean": "condition", "condition": "condition", "not_toggle": "condition",
            "membership_position": "condition", "delete_statement": "state", "insert_operation": "calculation",
            "swap_operands": "calculation", "wrap_abs": "calculation", "call_swap": "algorithm", "name_swap": "state", "value_source": "calculation"}


def repair_hints(data, observations, events, fix, report, hint, short):
    import difflib
    source = data.get("student_source", "")
    lines = source.splitlines()
    line = fix["line"]
    anchor = next((e for e in events if e.get("line") == line), None)
    before = ast.unparse(ast.parse(source)).splitlines()
    after = fix["source"].splitlines()
    diff = list(difflib.unified_diff(before, after, n=0, lineterm=""))
    removed = [x[1:].strip() for x in diff if x.startswith("-") and not x.startswith("---")]
    added = [x[1:].strip() for x in diff if x.startswith("+") and not x.startswith("+++")]
    code = lines[line - 1].strip() if 1 <= line <= len(lines) else ""
    values = [f"{k} = {short(v, 55)}" for k, v in (anchor or {}).get("locals", {}).items()
              if type(v) in (int, str, bool, list)][:4]
    out = [observations[0]] if observations else []
    if values:
        out.append(hint(2, "قيم مرصودة قبل تنفيذ السطر " + str(line) + ": " + "؛ ".join(values) + ".", event=anchor, line=line))
    out.append(hint(3, "راجع السطر " + str(line) + ": " + short(code, 120) + " — " + EXPLAIN.get(fix["family"], "راجع هذا السطر."),
                    event=anchor, line=line, authority="candidate"))
    out.append(hint(4, "جرّب المحرك " + str(report.get("screened", 0)) + " تعديلاً صغيراً على حلّك، وأعاد تشغيل التعديل الناجح: "
                    "تغيير هذا السطر وحده جعل مدخل الفشل يعطي الخرج الصحيح.", event=anchor, line=line, authority="witness_verified"))
    out.append(hint(5, "التعديل الذي نجح على مدخل الفشل. افهم سببه قبل اعتماده، ثم استخدم إعادة التحقق: نجاح مدخل واحد لا يثبت صحة كل الحالات.",
                    event=anchor, line=line, authority="witness_verified",
                    before=short(" / ".join(removed), 400), after=short(" / ".join(added), 400)))
    return out


def located_hint(data, events, located, hint, short):
    """Level-3 pointer from edits that fix the failing input but not every saved test."""
    lines = data.get("student_source", "").splitlines()
    line = located["line"]
    anchor = next((e for e in events if e.get("line") == line), None)
    code = lines[line - 1].strip() if 1 <= line <= len(lines) else ""
    if located.get("family") == "value_source":
        printed = located.get("printed_line")
        change = COMPENSATION.get(located.get("compensation"), "تعديل صغير")
        return hint(3, "راجع السطر " + str(line) + ": " + short(code, 120) + " — هنا تُحسب القيمة التي يطبعها السطر "
                    + str(printed) + ". سطر الطباعة نفسه لا يغيّر أي قيمة، لكن تعديل القيمة المطبوعة (" + change
                    + ") يصلح مدخل الفشل: إذن القيمة خاطئة قبل أن تصل إلى الطباعة. تتبّع كيف تتغير من هذا السطر حتى الطباعة.",
                    event=anchor, line=line, authority="candidate")
    return hint(3, "راجع السطر " + str(line) + ": " + short(code, 120) + " — تعديلات صغيرة على هذا السطر تصلح مدخل الفشل، "
                "لكن لا يوجد تعديل واحد صغير يصلح كل الاختبارات المحفوظة: المشكلة غالباً هنا، والإصلاح قد يحتاج أكثر من تغيير. "
                + EXPLAIN.get(located["family"], ""), event=anchor, line=line, authority="candidate")
