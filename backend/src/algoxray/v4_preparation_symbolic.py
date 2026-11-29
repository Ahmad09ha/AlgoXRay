"""Narrow AST-to-SMT proposal adapter. Never imports or executes the reference.

Supports a single integer field and direct top-level int(input()) binding.
Predicates are hypotheses, not proof of path feasibility or correctness.
"""
import ast
import importlib.util


def available():
    return importlib.util.find_spec("z3") is not None


def scalar_field(package):
    m = package["manifest"]
    fields = m["fields"]
    return fields[0] if "repeat" not in m and len(fields) == 1 and fields[0]["kind"] == "int" else None


def proposals(package, observed, *, max_cases=6):
    field = scalar_field(package)
    if field is None or not available():
        raise ValueError("SMT adapter unavailable or unsupported input shape")
    import z3
    tree = ast.parse(package["reference"])
    bindings = []
    for statement in tree.body:
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
            continue
        value = statement.value
        if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "int"
                and len(value.args) == 1 and not value.keywords and isinstance(value.args[0], ast.Call)
                and isinstance(value.args[0].func, ast.Name) and value.args[0].func.id == "input"
                and not value.args[0].args and not value.args[0].keywords):
            bindings.append(statement.targets[0].id)
    if len(bindings) != 1:
        raise ValueError("SMT adapter needs one direct integer stdin binding")
    variable = z3.Int("algoxray_input")
    name = bindings[0]

    def expression(node, depth=0):
        if depth > 12:
            raise ValueError("Expression too deep")
        sub = lambda child: expression(child, depth + 1)
        if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 10**12:
            return z3.IntVal(node.value)
        if isinstance(node, ast.Name) and node.id == name:
            return variable
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -sub(node.operand)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return z3.Not(sub(node.operand))
        if isinstance(node, ast.BinOp):
            lhs, rhs = sub(node.left), sub(node.right)
            if isinstance(node.op, ast.Add):
                return lhs + rhs
            if isinstance(node.op, ast.Sub):
                return lhs - rhs
            if isinstance(node.op, ast.Mult) and (isinstance(node.left, ast.Constant) or isinstance(node.right, ast.Constant)):
                return lhs * rhs
            if isinstance(node.op, ast.Mod) and isinstance(node.right, ast.Constant) and type(node.right.value) is int and node.right.value > 0:
                return lhs % rhs
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            lhs, rhs = sub(node.left), sub(node.comparators[0])
            op = type(node.ops[0])
            if op is ast.Lt: return lhs < rhs
            if op is ast.LtE: return lhs <= rhs
            if op is ast.Gt: return lhs > rhs
            if op is ast.GtE: return lhs >= rhs
            if op is ast.Eq: return lhs == rhs
            if op is ast.NotEq: return lhs != rhs
        if isinstance(node, ast.BoolOp):
            values = [sub(v) for v in node.values]
            return z3.And(*values) if isinstance(node.op, ast.And) else z3.Or(*values)
        raise ValueError("Unsupported predicate expression")

    seen = {c[field["name"]] for c in observed if type(c.get(field["name"])) is int}
    output = []
    # Prefer conditions including short-circuit boolean compositions, then comparisons.
    nodes = [n for n in ast.walk(tree) if isinstance(n, (ast.Compare, ast.BoolOp))]
    for node in nodes[:24]:
        try:
            expr = expression(node)
            if not z3.is_bool(expr):
                continue
            for polarity in (True, False):
                solver = z3.Solver()
                solver.set(timeout=150)
                solver.add(variable >= field["min"], variable <= field["max"])
                solver.add(expr if polarity else z3.Not(expr))
                if seen:
                    solver.add(z3.And(*(variable != value for value in sorted(seen))))
                if solver.check() == z3.sat:
                    value = solver.model().eval(variable, model_completion=True).as_long()
                    if value in seen:
                        continue
                    seen.add(value)
                    output.append({"case": {field["name"]: value}, "line": node.lineno,
                                   "predicate": ast.unparse(node)[:240], "polarity": polarity,
                                   "scope": "predicate target; actual execution required"})
                    if len(output) >= max_cases:
                        return output
        except (ValueError, z3.Z3Exception):
            continue
    return output
