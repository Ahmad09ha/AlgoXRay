"""Bounded scalar AST-to-SMT proposals; never execute reference code on host."""
import ast
import importlib.util

def available():
    return importlib.util.find_spec("z3") is not None

def scalar_field(package):
    m = package["manifest"]
    fs = m["fields"]
    return fs[0] if "repeat" not in m and len(fs) == 1 and fs[0]["kind"] == "int" else None

def _input_call(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "input" and not node.args and not node.keywords

def _names(stmt, width):
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
        raise ValueError("Unsupported scalar input assignment")
    target, value = stmt.targets[0], stmt.value
    if width == 1 and isinstance(target, ast.Name) and isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "int" and len(value.args) == 1 and not value.keywords and _input_call(value.args[0]):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)) and len(target.elts) == width and all(isinstance(n, ast.Name) for n in target.elts):
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "map" and not value.keywords and len(value.args) == 2:
            a, b = value.args
            if isinstance(a, ast.Name) and a.id == "int" and isinstance(b, ast.Call) and isinstance(b.func, ast.Attribute) and b.func.attr == "split" and not b.args and not b.keywords and _input_call(b.func.value):
                return [n.id for n in target.elts]
    raise ValueError("Unsupported scalar input binding")

def bindings(package, source=None):
    m = package["manifest"]
    fields = m["fields"]
    if "repeat" in m or not 1 <= len(fields) <= 6 or any(f["kind"] != "int" for f in fields):
        raise ValueError("SMT needs one to six scalar integers in a single body")
    tree = ast.parse(package["reference"] if source is None else source)
    body = list(tree.body)
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and type(body[0].value.value) is str:
        body.pop(0)
    if len(body) < len(m["lines"]):
        raise ValueError("Missing input bindings")
    result = {}
    for line, stmt in zip(m["lines"], body):
        names = _names(stmt, len(line))
        for field, name in zip(line, names):
            if name in result:
                raise ValueError("Repeated scalar binding")
            result[name] = field
    if set(result.values()) != {f["name"] for f in fields}:
        raise ValueError("Input layout not mapped")
    return tree, result

def supports(package):
    try:
        bindings(package)
        return available()
    except (SyntaxError, ValueError, RecursionError):
        return False

def proposals(package, observed, *, max_cases=6, target_source=None):
    if not available():
        raise ValueError("SMT adapter unavailable")
    import z3
    from .v4_contracts import parse_stdin, serialize
    if type(max_cases) is not int or not 1 <= max_cases <= 12:
        raise ValueError("Invalid symbolic case budget")
    m = package["manifest"]
    tree, names = bindings(package)
    fields = m["fields"]
    variables = {f["name"]: z3.Int("input_" + str(i)) for i, f in enumerate(fields)}
    env = {n: variables[k] for n, k in names.items()}
    base = [constraint for f in fields for constraint in (variables[f["name"]] >= f["min"], variables[f["name"]] <= f["max"])]
    def comparison(op, a, b):
        if isinstance(op, ast.Lt): return a < b
        if isinstance(op, ast.LtE): return a <= b
        if isinstance(op, ast.Gt): return a > b
        if isinstance(op, ast.GtE): return a >= b
        if isinstance(op, ast.Eq): return a == b
        if isinstance(op, ast.NotEq): return a != b
        raise ValueError("Unsupported comparison")
    for rel in m.get("relations", []):
        cls = {"le":ast.LtE,"lt":ast.Lt,"ge":ast.GtE,"gt":ast.Gt,"eq":ast.Eq,"ne":ast.NotEq}[rel["op"]]
        # R7: left + offset op right.
        base.append(comparison(cls(), variables[rel["left"]] + rel.get("offset", 0), variables[rel["right"]]))
    def expr(node, depth=0):
        if depth > 12: raise ValueError("Expression depth limit")
        sub = lambda n: expr(n, depth + 1)
        if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 10**12: return z3.IntVal(node.value)
        if isinstance(node, ast.Constant) and type(node.value) is bool: return z3.BoolVal(node.value)
        if isinstance(node, ast.Name) and node.id in env: return env[node.id]
        if isinstance(node, ast.UnaryOp):
            x = sub(node.operand)
            if isinstance(node.op, ast.USub) and z3.is_int(x): return -x
            if isinstance(node.op, ast.UAdd) and z3.is_int(x): return x
            if isinstance(node.op, ast.Not) and z3.is_bool(x): return z3.Not(x)
        if isinstance(node, ast.BinOp):
            a, b = sub(node.left), sub(node.right)
            if not z3.is_int(a) or not z3.is_int(b): raise ValueError("Integer operands required")
            if isinstance(node.op, ast.Add): return a+b
            if isinstance(node.op, ast.Sub): return a-b
            if isinstance(node.op, ast.Mult) and (isinstance(node.left, ast.Constant) or isinstance(node.right, ast.Constant)): return a*b
            if isinstance(node.right, ast.Constant) and type(node.right.value) is int and node.right.value > 0:
                if isinstance(node.op, ast.Mod): return a%b
                if isinstance(node.op, ast.FloorDiv): return a/b
        if isinstance(node, ast.Compare):
            values = [sub(n) for n in [node.left, *node.comparators]]
            if all(z3.is_int(x) for x in values):
                return z3.And(*(comparison(op,a,b) for op,a,b in zip(node.ops,values,values[1:])))
        if isinstance(node, ast.BoolOp):
            vals = [sub(n) for n in node.values]
            if all(z3.is_bool(v) for v in vals):
                return z3.And(*vals) if isinstance(node.op,ast.And) else z3.Or(*vals)
        raise ValueError("Unsupported predicate")
    def predicates(node, path=()):
        if isinstance(node,(ast.Compare,ast.BoolOp,ast.UnaryOp)):
            yield path,node
        for key,value in ast.iter_fields(node):
            if isinstance(value,ast.AST):
                yield from predicates(value,path+(key,))
            elif isinstance(value,list):
                for i,child in enumerate(value):
                    if isinstance(child,ast.AST): yield from predicates(child,path+(key,i))
    left=list(predicates(tree))[:24]
    tasks=[]
    # Structural comparison is a proposed input-level predicate difference, not
    # a claim that the corresponding path is reachable in either program.
    if target_source:
        try:
            other, other_names=bindings(package,target_source)
            if other_names == names:
                right=dict(predicates(other))
                for path,node in left:
                    if path in right and ast.dump(node)!=ast.dump(right[path]):
                        try:
                            a,b=expr(node),expr(right[path])
                            if z3.is_bool(a) and z3.is_bool(b):
                                tasks.append((node,z3.Xor(a,b),"mutant_predicate_difference",None))
                        except (ValueError,z3.Z3Exception): pass
        except (ValueError,SyntaxError,RecursionError): pass
    for _, node in left:
        try:
            value=expr(node)
            if z3.is_bool(value):
                tasks.extend((node,value if polarity else z3.Not(value),"predicate_polarity",polarity) for polarity in (True,False))
        except (ValueError,z3.Z3Exception): pass
    seen = {tuple(c[f["name"]] for f in fields) for c in observed if all(type(c.get(f["name"])) is int for f in fields)}
    output=[]
    for node,predicate,kind,polarity in tasks[:48]:
        solver=z3.Solver();solver.set(timeout=150)
        solver.add(*base,predicate)
        for values in sorted(seen):
            solver.add(z3.Or(*(variables[f["name"]]!=v for f,v in zip(fields,values))))
        if solver.check()!=z3.sat: continue
        model=solver.model()
        case={name:model.eval(v,model_completion=True).as_long() for name,v in variables.items()}
        try:
            if parse_stdin(m,serialize(m,case))!=case: continue
        except ValueError: continue
        key=tuple(case[f["name"]] for f in fields)
        if key in seen: continue
        seen.add(key)
        output.append({"case":case,"line":node.lineno,"predicate":ast.unparse(node)[:240],"polarity":polarity,"kind":kind,
                       "scope":"input predicate target only; isolated execution required"})
        if len(output)>=max_cases: break
    return output
