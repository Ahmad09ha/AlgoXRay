"""Conservative, single-input-dimension Python source estimates for catalog reports."""
import ast
from collections import Counter
from functools import cache


UNIT = (0, 0)
LINEAR = (1, 0)
SORT = (1, 1)


def _name(node):
    return node.id if isinstance(node, ast.Name) else None


def _call(node, name):
    return isinstance(node, ast.Call) and _name(node.func) == name and not node.keywords


def _combine(costs):
    values = list(costs)
    return None if None in values else max(values, default=UNIT)


def _multiply(left, right):
    if left is None or right is None:
        return None
    return (left[0] + right[0], left[1] + right[1])


def _format(cost, name):
    if cost is None:
        return None
    power, logarithm = cost
    terms = []
    if power:
        terms.append(name if power == 1 else f"{name}^{power}")
    if logarithm:
        terms.append(f"log {name}" if logarithm == 1 else f"(log {name})^{logarithm}")
    return "O(" + (" ".join(terms) or "1") + ")"


def analyze_blocks(source, manifest):
    """Recognize simple bounds. Results assume conventional builtins and unit-cost arithmetic."""
    try:
        tree = ast.parse(source)
        nodes = list(ast.walk(tree))
        if len(nodes) > 3200:
            return {"status": "unsupported", "blocks": [], "lines": [], "tips": []}
    except (SyntaxError, ValueError, RecursionError):
        return {"status": "unsupported", "blocks": [], "lines": [], "tips": []}

    fields = manifest["fields"]
    dimensions = {field[key] for field in fields for key in ("length_from", "rows_from", "cols_from") if key in field}
    axis = next((field["name"] for field in fields if field["name"] in dimensions),
                next((field["name"] for field in fields if field["kind"] == "int" and field["name"] == "n"), None))
    stores = Counter(node.id for node in nodes if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store))
    stores.update(node.arg for node in nodes if isinstance(node, ast.arg))
    stores.update(node.name for node in nodes if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)))
    stores.update(node.asname or node.name.split(".")[0] for node in nodes if isinstance(node, ast.alias))
    assignments = {node.targets[0].id: node.value for node in nodes if isinstance(node, ast.Assign) and
                   len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and stores[node.targets[0].id] == 1}

    def builtin(node, name):
        return _call(node, name) and stores[name] == 0

    def stdin_int(node):
        return builtin(node, "int") and len(node.args) == 1 and builtin(node.args[0], "input") and not node.args[0].args

    def stdin_map(mapper):
        if not builtin(mapper, "map") or len(mapper.args) != 2 or _name(mapper.args[0]) != "int" or stores["int"]:
            return False
        split = mapper.args[1]
        return (isinstance(split, ast.Call) and not split.args and not split.keywords and
                isinstance(split.func, ast.Attribute) and split.func.attr == "split" and builtin(split.func.value, "input")
                and not split.func.value.args)

    def stdin_list(node):
        return ((builtin(node, "list") or builtin(node, "sorted")) and len(node.args) == 1 and stdin_map(node.args[0]))

    scalar_fields = {field["name"] for field in fields if field["kind"] == "int"}
    headers = [line for line in manifest["lines"] if set(line) <= scalar_fields]
    tuple_reads = {}
    for node in nodes:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Tuple) and stdin_map(node.value):
            names = [_name(target) for target in node.targets[0].elts]
            if all(name is not None for name in names) and any(len(header) == len(names) and axis in header and names[header.index(axis)] == axis for header in headers):
                tuple_reads[node] = names
    axis_known = (axis is not None and stores[axis] == 1 and "repeat" not in manifest and
                  (stdin_int(assignments.get(axis)) or any(axis in names for names in tuple_reads.values())))
    label = axis
    if "repeat" in manifest:
        # AX-005: a multi-case input is read as X = int(input()) first; X (shown as t) is the size.
        first = next((s for s in tree.body if not isinstance(s, (ast.Import, ast.ImportFrom, ast.FunctionDef))), None)
        if (isinstance(first, ast.Assign) and len(first.targets) == 1 and isinstance(first.targets[0], ast.Name)
                and stdin_int(first.value) and stores[first.targets[0].id] == 1):
            axis, label, axis_known = first.targets[0].id, "t", True
    lists = [field for field in fields if field.get("kind") == "ints" and field.get("length_from") == axis]
    list_names = {name for name, value in assignments.items() if axis_known and stdin_list(value) and
                  (any(field["name"] == name for field in lists) or len(lists) == 1)}
    for node in nodes:
        if isinstance(node, ast.Attribute) and _name(node.value) in list_names and node.attr not in ("sort", "reverse", "copy", "count", "index"):
            list_names.discard(node.value.id)
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)) and _name(node.value) in list_names:
            list_names.discard(node.value.id)
    allowed_reads = {assignments[name] for name in list_names}
    plain_lists = {name for name, value in assignments.items() if isinstance(value, ast.List)}
    tips = []

    def bound(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return UNIT
        if axis_known and _name(node) == axis:
            return LINEAR
        if builtin(node, "len") and len(node.args) == 1 and _name(node.args[0]) in list_names:
            return LINEAR
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return bound(node.operand)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub)):
            return _combine((bound(node.left), bound(node.right)))
        return None

    def length(node):
        if _name(node) in list_names or node in allowed_reads:
            return LINEAR
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return UNIT
        if builtin(node, "range") and 1 <= len(node.args) <= 3:
            if len(node.args) == 3 and not (isinstance(node.args[2], ast.Constant) and
                    type(node.args[2].value) is int and node.args[2].value != 0):
                return None
            return _combine(bound(arg) for arg in node.args[:2])
        return None

    @cache
    def expression(node):
        if node is None or isinstance(node, (ast.Name, ast.Constant)):
            return UNIT
        if node in allowed_reads:
            return SORT if builtin(node, "sorted") else LINEAR
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)):
            if any(isinstance(child, (ast.List, ast.Tuple)) or _name(child) in list_names or
                   (isinstance(child, ast.Constant) and isinstance(child.value, (str, bytes))) for child in (node.left, node.right)):
                return None
            return _combine((expression(node.left), expression(node.right)))
        if isinstance(node, ast.Compare):
            if any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops) or any(_name(child) in list_names for child in (node.left, *node.comparators)):
                return None
            return _combine(expression(child) for child in (node.left, *node.comparators))
        if isinstance(node, ast.BoolOp):
            return _combine(map(expression, node.values))
        if isinstance(node, ast.UnaryOp):
            return expression(node.operand)
        if isinstance(node, ast.IfExp):
            return _combine(map(expression, (node.test, node.body, node.orelse)))
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return _combine(map(expression, node.elts))
        if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
            if _name(node.value) in list_names or builtin(node.value, "sorted"):
                return _combine((expression(node.value), expression(node.slice)))
        if stdin_int(node):
            return UNIT
        if builtin(node, "range"):
            return _combine(map(expression, node.args)) if length(node) is not None else None
        if builtin(node, "len") and len(node.args) == 1 and length(node.args[0]) is not None:
            return expression(node.args[0])
        if (builtin(node, "float") or builtin(node, "int")) and len(node.args) == 1 and _name(node.args[0]) not in list_names:
            return expression(node.args[0])
        if builtin(node, "print"):
            return _combine(_combine((length(arg) or UNIT, expression(arg))) for arg in node.args)
        if isinstance(node, ast.Call) and len(node.args) == 1 and any(builtin(node, name) for name in ("sum", "min", "max", "list", "sorted")):
            size = length(node.args[0])
            cost = SORT if size == LINEAR and builtin(node, "sorted") else size
            return _combine((expression(node.args[0]), cost))
        if builtin(node, "max") or builtin(node, "min"):
            return _combine(map(expression, node.args)) if len(node.args) >= 2 else None
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and _name(node.func.value) in list_names and not node.args and not node.keywords:
            if node.func.attr == "sort":
                return SORT
            if node.func.attr in ("reverse", "copy"):
                return LINEAR
        return None

    @cache
    def statement(node):
        if isinstance(node, ast.For):
            loop = _multiply(length(node.iter), _combine(map(statement, node.body)))
            return _combine((expression(node.iter), loop, *map(statement, node.orelse)))
        if isinstance(node, ast.If):
            return _combine((expression(node.test), *map(statement, node.body + node.orelse)))
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Tuple)
                and all(isinstance(e, ast.Name) for e in node.targets[0].elts) and stdin_map(node.value)):
            return UNIT  # AX-005: unpacking into k names reads k tokens: a constant.
        if isinstance(node, ast.Assign) and all(isinstance(target, ast.Name) for target in node.targets):
            return expression(node.value)
        if node in tuple_reads:
            return UNIT
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and isinstance(node.op, (ast.Add, ast.Sub)):
            return expression(node.value)
        if isinstance(node, (ast.Expr, ast.Return)):
            return expression(node.value)
        if isinstance(node, (ast.Pass, ast.Continue, ast.Break)):
            return UNIT
        if isinstance(node, ast.FunctionDef) and not node.decorator_list and not (node.args.defaults or any(node.args.kw_defaults)):
            return UNIT
        return None

    blocks = []
    lines = {}
    source_lines = len(source.splitlines())
    try:
        for node in nodes:
            kind = type(node).__name__.lower()
            if isinstance(node, (ast.Assign, ast.AugAssign, ast.Return, ast.Expr)):
                row = statement(node)
                lineno = node.lineno
                lines[lineno] = _combine((lines.get(lineno, UNIT), row))
            if isinstance(node, (ast.Module, ast.FunctionDef)):
                cost = _combine(map(statement, node.body))
                kind = "module" if isinstance(node, ast.Module) else "function"
            elif isinstance(node, (ast.For, ast.While, ast.If, ast.Try, ast.TryStar, ast.With, ast.Match, ast.AsyncFor, ast.AsyncWith, ast.AsyncFunctionDef)):
                cost = statement(node)
                if isinstance(node, ast.AsyncFunctionDef):
                    kind = "function"
            else:
                continue
            if len(blocks) < 128:
                blocks.append({"kind": kind, "line": getattr(node, "lineno", 1),
                               "end_line": getattr(node, "end_lineno", source_lines),
                               "estimate": _format(cost, label)})
    except RecursionError:
        return {"status": "unsupported", "blocks": [], "lines": [], "tips": []}

    for node in nodes:
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and _name(node.func.value) in plain_lists and
            node.func.attr == "pop" and len(node.args) == 1 and isinstance(node.args[0], ast.Constant) and
            type(node.args[0].value) is int and node.args[0].value == 0 and not node.keywords):
            tips.append({"kind": "front_pop", "line": node.lineno})
        if (isinstance(node, ast.Subscript) and builtin(node.value, "sorted") and len(node.value.args) == 1 and
            length(node.value.args[0]) == LINEAR and (isinstance(node.slice, ast.Constant) and
            type(node.slice.value) is int and node.slice.value == 0 or isinstance(node.slice, ast.UnaryOp) and
            isinstance(node.slice.op, ast.USub) and isinstance(node.slice.operand, ast.Constant) and node.slice.operand.value == 1)):
            tips.append({"kind": "sort_extremum", "line": node.lineno})
        if len(tips) >= 8:
            break
    # AX-006: legal sizes to measure, from the size field's own bound (never above it).
    top = None
    if axis_known and label == "t":
        top = (manifest.get("repeat") or {}).get("declared_max", (manifest.get("repeat") or {}).get("max"))
    elif axis_known:
        top = next((f.get("declared_max", f.get("max")) for f in fields if f["name"] == axis and f["kind"] == "int"), None)
    sizes = [x for x in (10, 100, 1000) if type(top) is int and x <= top] or ([top] if type(top) is int and top >= 1 else [])
    reason = None if axis_known else "no_size_axis"
    return {"status": "estimated", "size_field": label if axis_known else None, "blocks": blocks, "tips": tips,
            "suggested_sizes": sizes, "reason": reason,
            "lines": [{"line": line, "estimate": _format(cost, label)} for line, cost in sorted(lines.items())[:384]]}
