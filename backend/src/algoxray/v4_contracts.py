"""Declarative, bounded stdin grammar; packages are data, not host plugins."""
import hashlib,json,random,re,math
from collections import Counter
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from .v4_isolation import MAX_INPUT,MAX_SOURCE,LEGACY_MAX_INPUT,MAX_OUTPUT
from .v4_domain_grammar import GrammarPlan
from .v4_domain_codec import MAX_INTEGER

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()

MAX_LIST_LENGTH = 150000

class CapacityError(ValueError):
    """R6: a legal input of the statement that the worker cannot hold (a value above a bound
    lowered to follow a generation cap, or a size above the worker's list limit). It is not
    an illegal input and not a format mismatch; the input is still refused."""

CAPACITY_WORDING = " is within the problem's bounds but above the worker capacity of "

def _capacity_or_illegal(exc, manifest, case):
    """CapacityError when the case is legal with every cap-lowered bound at its source value."""
    from .v4_domain_runtime import DomainRuntime, source_view, declared_view
    fields = manifest.get("fields") if type(manifest) is dict else None
    if type(fields) is not list or not any(type(f) is dict and ("source_max" in f or any(
            type(c) is dict and "source_max" in c for c in (f.get("columns") or []) if f.get("kind") == "records")) for f in fields):
        return exc
    view = source_view(manifest)
    try:
        DomainRuntime(view).validate(case)
    except (ValueError, TypeError, KeyError):
        return exc
    declared = declared_view(manifest)
    over = []
    for f in declared["fields"]:
        bodies = case["cases"] if "repeat" in declared else [case]
        if "source_max" in f:
            values = [len(b[f["name"]]) if f["kind"] == "word" else max(b[f["name"]], default=f["min"]) for b in bodies]
            if any(v > f["max"] for v in values):
                over.append(f["name"] + CAPACITY_WORDING + str(f["max"]))
        for j, c in enumerate(f["columns"] if f["kind"] == "records" else []):
            if "source_max" in c and any(row[j] > c["max"] for b in bodies for row in b[f["name"]]):
                over.append("%s.%s%s%d" % (f["name"], c["name"], CAPACITY_WORDING, c["max"]))
    return CapacityError("; ".join(over) or ("Input" + CAPACITY_WORDING + "this package"))

def word_value(field,rng,size=None,index=None):
    """Finite textual domains are indivisible tokens, not character alphabets."""
    if "choices" in field:
        values=field["choices"]
        return values[index % len(values)] if index is not None else rng.choice(values)
    if "decimal_min" in field:
        from .v4_domain_shapes import decimal_bounds
        lo,hi=decimal_bounds(field)
        if size is not None:lo,hi=max(lo,10**(size-1)),min(hi,10**size-1)
        return str(rng.randint(lo,hi))
    if "separator" in field:
        from .v4_domain_shapes import word_size
        size=word_size(field,size)
        return field["separator"].join(rng.choice(field["alphabet"].replace(field["separator"],"")) for _ in range((size+1)//2))
    groups=field.get("required_groups",[])
    if groups:
        size=max(size,len(groups))
        chars=[rng.choice(field["alphabet"]) for _ in range(size)]
        for pos,group in zip(rng.sample(range(size),len(groups)),groups):chars[pos]=rng.choice(group)
        return "".join(chars)
    from .v4_domain_shapes import repair_word
    return repair_word(field,"".join(rng.choice(field["alphabet"]) for _ in range(size)))

def validate_word(f,base,word_limit=100):
    if type(f.get("min")) is not int or type(f.get("max")) is not int or not 0<=f["min"]<=f["max"]<=word_limit:
        raise ValueError("Invalid word length bounds")
    if set(f)==base|{"choices"}:
        choices=f["choices"]
        if type(choices) is not list or not 1<=len(choices)<=64 or any(type(x) is not str or not re.fullmatch(r"[!-~]{1,100}",x) for x in choices):
            raise ValueError("Word choices require 1..64 nonempty printable ASCII tokens")
        if len(set(choices))!=len(choices) or (min(map(len,choices)),max(map(len,choices)))!=(f["min"],f["max"]):
            raise ValueError("Word choices must be distinct; min/max must equal their shortest/longest lengths")
    elif set(f)==base|{"alphabet"}:
        if type(f["alphabet"]) is not str or not re.fullmatch(r"[!-~]+",f["alphabet"]) or len(set(f["alphabet"]))!=len(f["alphabet"]):
            raise ValueError("Invalid word alphabet; use unique printable ASCII characters")
    else:raise ValueError("Word requires exactly one of alphabet or choices")

def validate_manifest(m, *, list_limit=100, word_limit=100, input_limit=LEGACY_MAX_INPUT, offsets=False):
    if type(m) is dict and "schema_version" in m:
        from . import v4_spec_v2 as v2
        return v2.validate_manifest(m)
    if type(m) is not dict or not {"id","title","statement","fields","lines","output"}<=set(m)<={"id","title","statement","fields","lines","output","tolerance","output_count","relative_to"}:
        raise ValueError("Expected id,title,statement,fields,lines,output")
    if type(m["id"]) is not str or not re.fullmatch("[a-z0-9_]{1,60}",m["id"]): raise ValueError("Invalid id")
    for k,cap in (("title",120),("statement",8000)):
        if type(m[k]) is not str or not 1<=len(m[k])<=cap: raise ValueError("Invalid "+k)
    if m["output"] not in ("tokens","exact","unordered_tokens","float_tokens"): raise ValueError("Unsupported output policy")
    if m["output"]=="float_tokens":
        tolerance=m.get("tolerance")
        if type(tolerance) is not dict or set(tolerance)!={"abs","rel"} or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=.01 for v in tolerance.values()):
            raise ValueError("Supply explicit finite abs/rel tolerances in [0,.01]")
        if "output_count" in m and (type(m["output_count"]) is not int or not 1 <= m["output_count"] <= 1024):
            raise ValueError("Float output_count must be between 1 and 1024")
        if m.get("relative_to", "max_magnitude") not in ("max_magnitude", "expected"):
            raise ValueError("Invalid numeric relative tolerance basis")
    elif {"tolerance", "output_count", "relative_to"} & m.keys():
        raise ValueError("Numeric output options require float_tokens")
    if type(m["fields"]) is not list or not 1<=len(m["fields"])<=16: raise ValueError("Invalid fields")
    prior={}
    for f in m["fields"]:
        if type(f) is not dict or type(f.get("name")) is not str or not re.fullmatch("[a-z][a-z0-9_]{0,30}",f["name"]) or f["name"] in prior: raise ValueError("Invalid field name")
        k=f.get("kind")
        base={"name","kind","min","max"}
        if k=="int":
            if set(f)!=base or type(f["min"]) is not int or type(f["max"]) is not int or not -MAX_INTEGER<=f["min"]<=f["max"]<=MAX_INTEGER: raise ValueError("Invalid integer bounds")
        elif k=="word":
            validate_word(f,base,word_limit)
        elif k=="ints":
            # R6: version 2 admits "n-1 integers" as length_from n with length_offset -1.
            shifted=offsets and "length_offset" in f and "length_from" in f
            if set(f)-({"length_offset"} if shifted else set()) not in (base|{"length"},base|{"length_from"}) or type(f["min"]) is not int or type(f["max"]) is not int or not -MAX_INTEGER<=f["min"]<=f["max"]<=MAX_INTEGER: raise ValueError("Invalid list bounds")
            if "length" in f:
                if type(f["length"]) is not int or not 0<=f["length"]<=list_limit: raise ValueError("Invalid list length")
            else:
                off=f.get("length_offset",0)
                if shifted and (type(off) is not int or off==0 or not -3<=off<=3):raise ValueError("Invalid list length offset; use a nonzero integer in -3..3")
                p=prior.get(f["length_from"]) if type(f["length_from"]) is str else None
                if not p or p["kind"]!="int" or not 0<=p["min"]+off<=p["max"]+off<=list_limit: raise ValueError("Invalid dependent length")
        elif k=="matrix":
            if not base<=set(f) or set(f)-base-{"rows","rows_from","cols","cols_from","alphabet"} or type(f["min"]) is not int or type(f["max"]) is not int or not -MAX_INTEGER<=f["min"]<=f["max"]<=MAX_INTEGER:raise ValueError("Invalid matrix bounds")
            axis_limit=32
            if "alphabet" in f:
                alphabet=f["alphabet"]
                if type(alphabet) is not str or not re.fullmatch(r"[!-~]{1,94}",alphabet) or len(set(alphabet))!=len(alphabet) or (f["min"],f["max"])!=(0,len(alphabet)-1):
                    raise ValueError("Character matrix requires unique printable ASCII alphabet and its exact index bounds")
                axis_limit=1000
            for axis in ("rows","cols"):
                if (axis in f)==(axis+"_from" in f):raise ValueError("Specify exactly one matrix dimension")
                if axis in f:
                    if type(f[axis]) is not int or not 1<=f[axis]<=axis_limit:raise ValueError("Invalid matrix dimension")
                else:
                    p=prior.get(f[axis+"_from"]) if type(f[axis+"_from"]) is str else None
                    if not p or p["kind"]!="int" or not 1<=p["min"]<=p["max"]<=axis_limit:raise ValueError("Invalid dependent dimension")
        else: raise ValueError("Unsupported field kind")
        prior[f["name"]]=f
    lines=m["lines"]
    if type(lines) is not list or not lines or any(type(row) is not list or not row or any(type(n) is not str for n in row) for row in lines):
        raise ValueError("Invalid lines")
    flat=[n for row in lines for n in row]
    if flat!=list(prior): raise ValueError("Lines must list every field exactly once in field order")
    for row in lines:
        if any(prior[n]["kind"]=="matrix" for n in row) and len(row)!=1:raise ValueError("Matrix must occupy its own line group")
    # Worst-case encoded size: do not admit a grammar that can generate oversized inputs.
    total=0
    for f in m["fields"]:
        width=max(len(str(f["min"])),len(str(f["max"])))+1
        if f["kind"]=="int":total+=width
        elif f["kind"]=="word":total+=f["max"]+1
        elif f["kind"]=="ints":total+=width*(f["length"] if "length" in f else prior[f["length_from"]]["max"]+f.get("length_offset",0))
        else:
            sizes=[f[a] if a in f else prior[f[a+"_from"]]["max"] for a in ("rows","cols")]
            total+=sizes[0]*(sizes[1]+1) if "alphabet" in f else width*sizes[0]*sizes[1]
    if total>input_limit:raise ValueError("Maximum input size exceeds worker budget")
    return m

from .v4_domain_runtime import dimension

def validate_case(m,case):
    if type(m) is GrammarPlan:return m.validate(case)
    if type(m) is dict and "schema_version" in m:
        from . import v4_spec_v2 as v2
        return v2.validate_case(m,case)
    if type(case) is not dict or set(case)!={f["name"] for f in m["fields"]}: raise ValueError("Wrong case fields")
    for f in m["fields"]:
        v=case[f["name"]]; lo,hi=f["min"],f["max"]
        if f["kind"]=="int": ok=type(v) is int and lo<=v<=hi
        elif f["kind"]=="word": ok=type(v) is str and lo<=len(v)<=hi and (v in f["choices"] if "choices" in f else all(x in f["alphabet"] for x in v))
        elif f["kind"]=="matrix":
            ok=type(v) is list and len(v)==dimension(f,"rows",case) and all(type(row) is list and len(row)==dimension(f,"cols",case) and all(type(x) is int and lo<=x<=hi for x in row) for row in v)
        else:
            size=dimension(f,"length",case)
            ok=type(v) is list and len(v)==size and all(type(x) is int and lo<=x<=hi for x in v)
        if not ok: raise ValueError("Illegal "+f["name"])
    return case

def _format_body(m,case,skip_empty=()):
    """Internal encoder: caller must already have validated the concrete body."""
    alphabets={f["name"]:f["alphabet"] for f in m.get("fields",[]) if f["kind"]=="matrix" and "alphabet" in f}
    def token(name):
        v=case[name]
        if name in alphabets:
            alphabet=alphabets[name]
            return "\n".join("".join(alphabet[x] for x in row) for row in v)
        if type(v) is list and v and type(v[0]) is list:return "\n".join(" ".join(map(str,row)) for row in v)
        return " ".join(map(str,v)) if type(v) is list else str(v)
    # An empty edge list occupies no line at all (zero edge rows follow).
    rows=[line for line in m["lines"] if not (len(line)==1 and line[0] in skip_empty and case[line[0]]==[])]
    return "\n".join(" ".join(token(n) for n in line) for line in rows)+"\n" if rows else ""

def serialize(m,case):
    if type(m) is GrammarPlan:return m.serialize(case)
    if type(m) is dict and "schema_version" in m:
        from . import v4_spec_v2 as v2
        return v2.serialize(m,case)
    validate_case(m,case)
    s=_format_body(m,case)
    if len(s.encode())>MAX_INPUT: raise ValueError("Input too large")
    return s

def generate(m,seed,count):
    if type(m) is GrammarPlan:
        rng=random.Random(seed)
        for i in range(count):yield m.construct(rng.getrandbits(32),"minimum" if i==0 else "maximum" if i==1 else "varied")
        return
    if type(m) is dict and "schema_version" in m:
        from . import v4_spec_v2 as v2
        yield from v2.generate(m,seed,count);return
    rng=random.Random(seed)
    for i in range(count):
        c={}
        for f in m["fields"]:
            lo,hi=f["min"],f["max"]
            def number(): return lo if i==0 else hi if i==1 else rng.choice([lo,hi,rng.randint(lo,hi)])
            if f["kind"]=="int": v=number()
            elif f["kind"]=="word":
                size=number(); v=word_value(f,rng,size)
            elif f["kind"]=="matrix":v=[[number() for _ in range(dimension(f,"cols",c))] for _ in range(dimension(f,"rows",c))]
            else:
                size=f["length"] if "length" in f else c[f["length_from"]]
                v=[number() for _ in range(size)]
            c[f["name"]]=v
        yield validate_case(m,c)

def complexity(m,c):
    if type(m) is GrammarPlan:return m.complexity(c)
    if type(m) is dict and "schema_version" in m:
        from . import v4_spec_v2 as v2
        return v2.complexity(m,c)
    """Lexicographic structural size, then magnitude of values."""
    from .v4_shrinking import complexity as measure
    return measure(m,c)

def smaller(m,c):
    if type(m) is GrammarPlan:
        yield from m.smaller(c);return
    if type(m) is dict and "schema_version" in m:
        from . import v4_spec_v2 as v2
        yield from v2.smaller(m,c);return
    from .v4_shrinking import candidates
    yield from candidates(m,c)

def numeric_output(manifest, output):
    tokens = output.split()
    count = manifest.get("output_count")
    if count is not None and len(tokens) != count:
        raise ValueError("Unexpected number of numeric output tokens")
    values = []
    for token in tokens:
        if len(token) > 128 or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", token):
            raise ValueError("Unsupported numeric token")
        value = Decimal(token)
        if not value.is_finite() or abs(value.as_tuple().exponent) > 256:
            raise ValueError("Unsupported numeric magnitude")
        values.append(value)
    return values

def equal(m,a,b):
    if m["output"]=="tokens":return a.split()==b.split()
    if m["output"]=="unordered_tokens":return Counter(a.split())==Counter(b.split())
    if m["output"]=="exact":return a==b
    if m["output"]!="float_tokens":return False
    try:
        left, right = numeric_output(m, a), numeric_output(m, b)
        if len(left) != len(right):
            return False
        with localcontext() as ctx:
            ctx.prec = 768
            absolute = Decimal(str(m["tolerance"]["abs"]))
            relative = Decimal(str(m["tolerance"]["rel"]))
            return all(abs(actual - expected) <= max(absolute, relative * (abs(expected) if m.get("relative_to") == "expected" else max(abs(actual), abs(expected))))
                       for actual, expected in zip(left, right))
    except (ValueError, InvalidOperation):
        return False

def parse_stdin(manifest, stdin):
    """Parse the declared line layout and reject extra lines or tokens."""
    if type(manifest) is GrammarPlan:return manifest.parse(stdin)
    if manifest.get("schema_version")==2:
        from .v4_domain_adapter import project_simple_v2
        plan=project_simple_v2(manifest)
        if plan is not None:return plan.parse(stdin)
    from .v4_domain_codec import LineReader,integers
    reader=LineReader(stdin,MAX_INPUT if manifest.get("schema_version")==2 else LEGACY_MAX_INPUT)
    read_row=reader.read_row
    fields = {field["name"]: field for field in manifest["fields"]}

    def body():
        case = {}
        for line in manifest["lines"]:
            if len(line) == 1 and fields[line[0]]["kind"] == "edges":
                from .v4_domain_graph import edge_count
                count = edge_count(fields[line[0]], case)
                if count > MAX_LIST_LENGTH:
                    raise CapacityError("%s has %d edges, which%s%d" % (line[0], count, CAPACITY_WORDING, MAX_LIST_LENGTH))
                if not 0 <= count <= MAX_LIST_LENGTH:
                    raise ValueError("Invalid edge count for " + line[0])
                case[line[0]] = [integers(read_row()) for _ in range(count)]
                continue
            if len(line) == 1 and fields[line[0]]["kind"] == "records":
                # R6: count rows of the same k integer columns.
                from .v4_records import row_count
                count, width = row_count(fields[line[0]], case), len(fields[line[0]]["columns"])
                if count > MAX_LIST_LENGTH:
                    raise CapacityError("%s has %d rows, which%s%d" % (line[0], count, CAPACITY_WORDING, MAX_LIST_LENGTH))
                if not 0 <= count <= MAX_LIST_LENGTH:
                    raise ValueError("Invalid record count for " + line[0])
                rows = []
                for _ in range(count):
                    row = read_row()
                    if len(row) != width:
                        raise ValueError("Wrong number of tokens for %s: each row has %d" % (line[0], width))
                    rows.append(integers(row))
                case[line[0]] = rows
                continue
            tokens = read_row()
            for name in line:
                field = fields[name]
                kind = field["kind"]
                if kind == "matrix":
                    def decode_row(parts):
                        if "alphabet" not in field:
                            return integers(parts)
                        alphabet=field["alphabet"]
                        if len(parts)!=1 or any(ch not in alphabet for ch in parts[0]):
                            raise ValueError("Invalid compact character matrix row for "+name)
                        return [alphabet.index(ch) for ch in parts[0]]
                    matrix = [decode_row(tokens)]
                    for _ in range(1, dimension(field, "rows", case)):
                        matrix.append(decode_row(read_row()))
                    case[name] = matrix
                    tokens = []
                elif kind == "ints":
                    length = dimension(field, "length", case)
                    # A size within its declared bound but above the worker's list limit is capacity.
                    if length > MAX_LIST_LENGTH:
                        raise CapacityError("%s has %d elements, which%s%d" % (name, length, CAPACITY_WORDING, MAX_LIST_LENGTH))
                    if not 0 <= length <= MAX_LIST_LENGTH or len(tokens) < length:
                        raise ValueError("Wrong number of tokens for " + name)
                    case[name] = integers(tokens[:length])
                    tokens = tokens[length:]
                elif kind == "int":
                    if not tokens:
                        raise ValueError("Missing integer " + name)
                    case[name] = integers(tokens[:1])[0]
                    # R6 "separate limits": an input is legal up to the declared maximum;
                    # the generation cap (max) bounds only generated cases.
                    if not field["min"] <= case[name] <= field.get("declared_max", field["max"]):
                        raise ValueError("Illegal " + name)
                    tokens = tokens[1:]
                else:
                    # Serialization leaves an empty slot for empty words. With
                    # multiple optional words there is no unambiguous whitespace grammar.
                    if field["min"] == 0 and len(line) != 1:
                        raise ValueError("An optional word requires its own line for text input")
                    case[name] = tokens[0] if tokens else ""
                    tokens = tokens[1:]
            if tokens:
                raise ValueError("Unexpected extra input tokens")
        return case

    if "repeat" in manifest:
        count = integers(read_row())
        if len(count) != 1 or not manifest["repeat"]["min"] <= count[0] <= manifest["repeat"].get("declared_max", manifest["repeat"]["max"]):
            raise ValueError("Invalid repeated case count")
        case = {"t": count[0], "cases": [body() for _ in range(count[0])]}
    else:
        case = body()
    reader.finish()
    try:
        return validate_case(manifest, case)
    except CapacityError:
        raise
    except ValueError as exc:
        raise _capacity_or_illegal(exc, manifest, case) from None

def validate_package(p, *, allow_pending_review=False):
    if type(p) is not dict or not {"manifest","reference","controls"}<=set(p)<={"manifest","reference","controls","reference_alt","provenance","intake","checker","catalog","test_plan","logic_contract"}: raise ValueError("Expected manifest,reference,controls")
    m=validate_manifest(p["manifest"])
    if "checker" in p:
        from .v4_checker import validate_checker,semantic_answer
        validate_checker(m,p["checker"])
    if type(p["reference"]) is not str or not 1<=len(p["reference"].encode())<=MAX_SOURCE: raise ValueError("Invalid reference")
    if "reference_alt" in p and (type(p["reference_alt"]) is not str or not 1<=len(p["reference_alt"].encode())<=MAX_SOURCE or p["reference_alt"]==p["reference"]):raise ValueError("Alternative reference must be distinct and bounded")
    catalog = p.get("catalog")
    if catalog is not None:
        from .v4_catalog import validate_catalog_metadata
        validate_catalog_metadata(p)
    if "test_plan" in p:
        from .v4_test_plan import validate_test_plan
        validate_test_plan(p)
    if "logic_contract" in p:
        from .v4_preparation_properties import validate_contract, property_observations
        validate_contract(p)
    min_controls = 1 if catalog else 2
    if type(p["controls"]) is not list or not 1 <= len(p["controls"]) <= 8:
        raise ValueError(f"Supply {min_controls}–8 independently known controls")
    # AX-002: one input of a multi-case problem (t cases) holds t independently known checks.
    def known_cases(control):
        case = control.get("case") if type(control) is dict else None
        return len(case["cases"]) if m.get("repeat") and type(case) is dict and type(case.get("cases")) is list else 1
    if sum(known_cases(c) for c in p["controls"]) < min_controls:
        raise ValueError(f"Supply {min_controls}–8 independently known controls, or one input holding at least {min_controls} cases")
    for c in p["controls"]:
        if type(c) is not dict or set(c) not in ({"case","expected"}, {"case","expected","origin"}) or type(c["expected"]) is not str or len(c["expected"].encode("utf-8"))>MAX_OUTPUT: raise ValueError("Invalid control")
        if "origin" in c and c["origin"] not in ("published", "independent_calculation", "owner_reviewed"):
            raise ValueError("A control requires an independently known expected output")
        if catalog and "origin" not in c:
            raise ValueError("Catalog controls require an explicit source")
        serialize(m,c["case"])
        if m["output"] == "float_tokens":
            numeric_output(m, c["expected"])
        if "checker" in p and semantic_answer(m,p["checker"],c["case"],c["expected"])["status"]!="accepted":
            raise ValueError("Control violates semantic checker")
        if "logic_contract" in p and any(x["status"] != "satisfied" for x in property_observations(p,c["case"],c["expected"])):
            raise ValueError("Control violates reviewed logic property")
    if len({digest(c["case"]) for c in p["controls"]})!=len(p["controls"]): raise ValueError("Duplicate controls")
    if "intake" in p:
        from .v4_intake import validate_intake
        validate_intake(p["intake"],m["statement"])
        from .v4_draft_review import sample_issues, capacity_issue
        issues=sample_issues(m,p["intake"])
        if issues and not allow_pending_review:
            if all(capacity_issue(x) for x in issues):
                raise ValueError("Published examples are legal but above the worker capacity; approval needs a review of: "+"; ".join(issues))
            raise ValueError("Draft does not match supplied input examples: "+"; ".join(issues))
    if "provenance" in p:
        from .v4_draft_review import validate_provenance
        validate_provenance(p, allow_pending_review=allow_pending_review)
    return p

class PackageStore:
    def __init__(self,root): self.root=Path(root)
    def save(self,p):
        validate_package(p); key=digest(p)
        self.root.mkdir(parents=True,exist_ok=True)
        file=self.root/(key+".json")
        if file.exists():
            self.load(key)
        else:
            with file.open("x",encoding="utf-8") as f: json.dump(p,f,ensure_ascii=True,indent=2)
        return key
    def load(self,key):
        if type(key) is not str or not re.fullmatch("[0-9a-f]{64}",key): raise ValueError("Invalid package hash")
        path=self.root/(key+".json")
        if not path.is_file(): raise ValueError("Unknown package")
        p=json.loads(path.read_text(encoding="utf-8"))
        if digest(p)!=key: raise ValueError("Package hash mismatch")
        return validate_package(p)
    def list(self, *, exclude_catalog=False):
        output=[]
        for f in sorted(self.root.glob("*.json")):
            try:
                p=self.load(f.stem)
                if not exclude_catalog or "catalog" not in p:
                    output.append({"key":f.stem,"manifest":p["manifest"]})
            except (ValueError,OSError): continue
        return output
