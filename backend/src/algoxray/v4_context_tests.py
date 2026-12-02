"""Context-aware test selection for prepared suites (DE-21).

Three sources of context, none of them a verdict:
  * the statement's own special answers ("print -1 if ...", "YES"/"NO"),
  * dense legal inputs (equal and adjacent values, tiny sizes) drawn from a
    narrowed copy of the reviewed domain and re-validated against the original,
  * the trusted reference's decision lines (if/while/for) and the line steps a
    candidate makes the reference take.

One isolated worker call runs the reference over a batch of candidates and
reports which steps and which answers each one produced. That observation only
ranks candidates. A chosen candidate becomes a test exclusively through the
normal oracle (two isolated reference runs) like every other prepared test.
"""
import ast
import copy
import json
import random
import re

from .v4_contracts import parse_stdin, serialize
from .v4_test_plan import construct

VERSION = 1
CONTEXT_PICKS = 4
MAX_CANDIDATES = 30
MAX_CANDIDATE_BYTES = 1200
MAX_BATCH_BYTES = 14000
PROBE_SECONDS = 2.0

# A constant worker program: the reference and the inputs arrive as data on
# stdin, never interpolated into source. Output stays far below the guest cap.
PROBE_SOURCE = r'''
import hashlib, io, json, sys, time
req = json.loads(sys.stdin.read())
code = compile(req["source"], "reference.py", "exec")
inputs = req["inputs"]
budget = float(req["seconds"])
started = time.monotonic()
table = {}
runs = []
class Stop(Exception):
    pass
class Capture(io.StringIO):
    def write(self, s):
        if self.tell() + len(s) > 65536:
            raise Stop()
        return super().write(s)
def one(text, limit):
    seen = set()
    last = {}
    deadline = time.monotonic() + limit
    def tracer(frame, event, arg):
        if frame.f_code.co_filename != "reference.py":
            return None
        if time.monotonic() > deadline:
            raise Stop()
        key = id(frame)
        if event == "call":
            last[key] = -frame.f_code.co_firstlineno
        elif event == "line":
            seen.add((last.get(key, 0), frame.f_lineno))
            last[key] = frame.f_lineno
        elif event == "return":
            seen.add((last.pop(key, 0), 0))
        return tracer
    out = Capture()
    saved_in, saved_out = sys.stdin, sys.stdout
    status = "ok"
    try:
        sys.stdin = io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="utf-8", newline=None)
        sys.stdout = out
        sys.settrace(tracer)
        exec(code, {"__name__": "__main__", "__file__": "reference.py"})
    except Stop:
        status = "timeout"
    except SystemExit as exc:
        status = "ok" if exc.code in (None, 0) else "exception"
    except BaseException:
        status = "exception"
    finally:
        sys.settrace(None)
        sys.stdin, sys.stdout = saved_in, saved_out
    value = out.getvalue()
    mask = 0
    for arc in seen:
        mask |= 1 << table.setdefault(arc, len(table))
    lines = [x.strip() for x in value.strip().splitlines() if x.strip()][:64]
    return {"s": status, "m": format(mask, "x"),
            "h": hashlib.sha256(value.encode("utf-8")).hexdigest()[:12],
            "l": [x[:24] for x in lines]}
done = 0
for text in inputs:
    left = budget * 0.8 - (time.monotonic() - started)
    if left <= 0.02:
        break
    runs.append(one(text, min(0.25, left)))
    done += 1
    if len(json.dumps(runs)) > 5200:
        runs[-1]["l"] = runs[-1]["l"][:2]
    if len(json.dumps(runs)) > 5600:
        break
arcs = sorted(table, key=table.get)
print(json.dumps({"v": 1, "done": done, "arcs": arcs, "runs": runs}, separators=(",", ":")))
'''

# The section heading is capitalised; the Codeforces header line "output / stdout" is not a section.
_OUTPUT = re.compile(r"\n[ \t]*Output[ \t]*\n(.*?)(?=\n[ \t]*(?:Examples?|Note|Notes|Input|Interaction|Scoring)[ \t]*\n|\Z)", re.S)
_HEADER = re.compile(r"\s*(?:stdout|standard output)\b", re.I)
_SENTENCE = re.compile(r"[^.\n]*\b(?:print|output|write|answer|return|display)\b[^.\n]*", re.I)
_QUOTED = re.compile(r"[\"\u201c\u00ab'\u2018]\s*([A-Za-z0-9][A-Za-z0-9 _-]{0,19}?)\s*[\"\u201d\u00bb'\u2019]")
_UPPER = re.compile(r"(?<![A-Za-z0-9_])([A-Z]{2,12})(?![A-Za-z0-9_])")
_NUMBER_IF = re.compile(r"\b(?:print|output|write|answer)\s+(?:the\s+)?(?:number\s+)?[\"\u201c']?(-?\d{1,3})[\"\u201d']?\s+(?:if|when|instead|in\s+case)", re.I)
_MINUS_ONE = re.compile(r"(?<![\w.])-\s?1(?![\w.])")
_NOT_ANSWERS = {"ASCII", "UTF", "GCD", "LCM", "XOR", "AND", "OR", "NOT", "MEX", "LIS", "DP", "ID", "OK"}


def output_section(statement):
    for match in _OUTPUT.finditer("\n" + (statement or "")):
        if not _HEADER.match(match.group(1)):
            return match.group(1)
    return ""


def statement_literals(statement):
    """Answers the statement names explicitly, in order of appearance."""
    found = []
    def keep(token):
        token = token.strip()
        if token and token.casefold() not in {x.casefold() for x in found}:
            found.append(token)
    for sentence in _SENTENCE.findall(output_section(statement)):
        for token in _QUOTED.findall(sentence):
            keep(token)
        for token in _UPPER.findall(sentence):
            if token not in _NOT_ANSWERS:
                keep(token)
        for token in _NUMBER_IF.findall(sentence):
            keep(token)
        if _MINUS_ONE.search(sentence):
            keep("-1")
    return found[:8]


def decision_lines(reference):
    """Lines of if/while/for statements: where the reference makes a choice."""
    try:
        tree = ast.parse(reference)
    except SyntaxError:
        return []
    lines = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.While, ast.For)):
            lines.setdefault(node.lineno, {"If": "if", "While": "while", "For": "for"}[type(node).__name__])
    return [{"line": line, "kind": kind} for line, kind in sorted(lines.items())]


def _narrow(manifest, mode, rng):
    """A sub-domain: literal bounds only shrink; constraints are kept as they are."""
    m = copy.deepcopy(manifest)
    span = rng.choice((2, 3, 5, 8))
    window = rng.choice((1, 2, 3))
    def shrink(field, width):
        lo, hi = field.get("min"), field.get("max")
        if type(lo) is int and type(hi) is int and hi - lo > width:
            field["max"] = lo + width
    def dense(field):
        lo, hi = field.get("min"), field.get("max")
        if type(lo) is int and type(hi) is int and hi - lo > window:
            base = rng.choice((lo, (lo + hi) // 2, hi - window, rng.randint(lo, hi - window)))
            field["min"], field["max"] = base, base + window
    for field in m.get("fields", []):
        kind = field.get("kind")
        if kind == "int":
            shrink(field, span if mode != "dense" else 20)
        elif kind == "ints" and mode in ("dense", "small_dense"):
            dense(field)
        elif kind == "word":
            shrink(field, span if mode != "dense" else 20)
            alphabet = field.get("alphabet")
            if mode in ("dense", "small_dense") and type(alphabet) is str and len(alphabet) > 2:
                field["alphabet"] = alphabet[:2]
        elif kind == "matrix" and mode in ("dense", "small_dense"):
            dense(field)
    if isinstance(m.get("repeat"), dict):
        shrink(m["repeat"], 3)
    return m


def candidate_seed(seed):
    """Candidate draws use their own stream so the preparation's draws stay as they were."""
    return (seed ^ 0xDE21) & 0xFFFFFFFF


def candidate_cases(manifest, seed, count=MAX_CANDIDATES):
    """Legal inputs of five kinds; each re-validated under the original domain.
    small/dense/small_dense come from a narrowed copy of the domain; level and
    wide are drawn from the full domain (wide = uniform over every bound)."""
    rng = random.Random(seed)
    plans = ("small_dense", "small", "dense", "level", "wide")
    out, seen = [], set()
    for index in range(count * 3):
        if len(out) >= count:
            break
        mode = plans[index % len(plans)]
        case_seed = rng.getrandbits(32)
        try:
            if mode == "level":
                level = ("minimum", "middle", "near_limits")[(index // len(plans)) % 3]
                case = construct(manifest, case_seed, level)
            elif mode == "wide":
                case = construct(manifest, case_seed, "varied")
            else:
                case = construct(_narrow(manifest, mode, random.Random(case_seed)), case_seed, "varied")
            stdin = serialize(manifest, case)
            if parse_stdin(manifest, stdin) != case:
                continue
        except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
            continue
        if len(stdin.encode("utf-8")) > MAX_CANDIDATE_BYTES or stdin in seen:
            continue
        seen.add(stdin)
        out.append({"case": case, "stdin": stdin, "kind": mode})
    return out


def probe_request(reference, inputs, seconds):
    return json.dumps({"source": reference, "inputs": inputs, "seconds": seconds}, ensure_ascii=True)


def read_probe(result, expected_inputs):
    """Strict shape check of the guest observation. Anything else is unavailable."""
    if type(result) is not dict or result.get("status") != "ok" or type(result.get("stdout")) is not str:
        return None
    try:
        data = json.loads(result["stdout"])
    except ValueError:
        return None
    if type(data) is not dict or data.get("v") != 1 or type(data.get("arcs")) is not list or type(data.get("runs")) is not list:
        return None
    runs = data["runs"]
    if len(runs) > expected_inputs or data.get("done") != len(runs):
        return None
    arcs = []
    for arc in data["arcs"]:
        if type(arc) is not list or len(arc) != 2 or not all(type(x) is int for x in arc):
            return None
        arcs.append(tuple(arc))
    parsed = []
    for run in runs:
        if type(run) is not dict or run.get("s") not in ("ok", "timeout", "exception") or type(run.get("m")) is not str \
                or type(run.get("l")) is not list or not all(type(x) is str for x in run["l"]) or type(run.get("h")) is not str:
            return None
        try:
            mask = int(run["m"], 16) if run["m"] else 0
        except ValueError:
            return None
        if mask >> len(arcs):
            return None
        covered = {arcs[i] for i in range(len(arcs)) if mask >> i & 1}
        parsed.append({"status": run["s"], "arcs": covered, "lines": run["l"], "output": run["h"]})
    return parsed


def _hits(lines, literals):
    folded = {x.casefold() for x in lines}
    return {x for x in literals if x.casefold() in folded}


def branch_report(reference, arcs):
    """For each decision line: how many different next steps were observed."""
    rows = []
    for item in decision_lines(reference):
        nxt = {b for a, b in arcs if a == item["line"]}
        rows.append({**item, "next_steps": len(nxt), "both_ways": len(nxt) >= 2,
                     "reached": any(b == item["line"] for _, b in arcs)})
    return {"decisions": len(rows), "reached": sum(r["reached"] for r in rows),
            "both_ways": sum(r["both_ways"] for r in rows), "lines": rows,
            "basis": "line-to-line steps of the trusted reference on the probed inputs; approximate branch coverage"}


def choose(reference, literals, baseline, candidates, limit):
    """Greedy, in this order: a statement answer not seen yet, new reference steps,
    then a new answer value from a kind of input not picked yet (dense, small, level)."""
    arcs = set().union(*(b["arcs"] for b in baseline)) if baseline else set()
    answers = {b["output"] for b in baseline}
    reached = set().union(*(_hits(b["lines"], literals) for b in baseline)) if baseline else set()
    before_arcs, before_reached = set(arcs), set(reached)
    pool = [c for c in candidates if c["probe"]["status"] == "ok"]
    picks, kinds = [], set()
    def score(c):
        p = c["probe"]
        return (len(_hits(p["lines"], literals) - reached), len(p["arcs"] - arcs),
                int(p["output"] not in answers), int(c["kind"] not in kinds), -len(c["stdin"]))
    while pool and len(picks) < limit:
        best = max(pool, key=score)
        special, new_arcs, new_answer, _, _ = score(best)
        if not (special or new_arcs or new_answer):
            break
        reason = "special_answer" if special else "new_reference_steps" if new_arcs else "new_answer"
        picks.append({**best, "reason": reason, "new_steps": new_arcs})
        pool.remove(best)
        kinds.add(best["kind"])
        arcs |= best["probe"]["arcs"]
        answers.add(best["probe"]["output"])
        reached |= _hits(best["probe"]["lines"], literals)
    order = {x: i for i, x in enumerate(literals)}
    return picks, {
        "version": VERSION,
        "statement_answers": list(literals),
        "answers_reached_before": sorted(before_reached, key=order.get),
        "answers_reached": sorted(reached, key=order.get),
        "answers_unreached": [x for x in literals if x not in reached],
        "steps_before": len(before_arcs), "steps_after": len(arcs),
        "branches_before": {k: v for k, v in branch_report(reference, before_arcs).items() if k != "lines"},
        "branches": branch_report(reference, arcs),
    }
