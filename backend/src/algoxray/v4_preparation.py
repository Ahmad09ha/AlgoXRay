"""Private, bounded preparation of reusable suites for reviewed V4 packages.

Artifacts are local observations, never a grant of approval or a public verdict.
Only the existing isolated executor and reviewed oracle may judge a case.
"""
import ast
import copy
import json
import importlib.metadata
import random
import re
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile

from .v4_checker import judge_output
from .v4_contracts import digest, parse_stdin, serialize, validate_package, GrammarPlan
from .v4_engine import oracle
from .v4_guidance import hypothesis_cases, case_schema
from .v4_isolation import MAX_SOURCE, configured_image, execute_stdio, transient_infrastructure
from .v4_provider import OllamaProvider, ProviderError, bounded_propose, validated_result
from .v4_run_report import sha
from .v4_test_plan import LEVELS, construct, plan
from . import v4_preparation_symbolic as symbolic
from . import v4_preparation_structured as structured
from . import v4_preparation_quality as quality
from .v4_preparation_suite import select_suite
from .v4_preparation_properties import property_observations, relation_observation, transform
from .v4_preparation_knowledge import context as knowledge_context_for, GUIDANCE

VERSION = 1
TOOLS = ("targeted_case", "boundary", "hypothesis", "pattern", "literal_boundaries", "semantic_mutation", "hypothesis_target", "symbolic_predicate", "metamorphic_probe", "structured_cases")
GENERATED_LEVELS = LEVELS[1:]
SCOPE = "Finite prepared observations under the reviewed package; not proof of correctness or permission to publish."
PREPARATION_POLICIES = ("model", "fixed", "without_mutation_feedback", "without_relations", "without_solver")


def adaptive_search_saturated(*, policy, mandatory_complete, coverage, mutants, decisions, has_additional_tests):
    """End repetitive model exploration only after the existing evidence is strong.

    This never replaces publication checks, changes the fixed research policy,
    or treats provider failures as evidence of saturation.
    """
    if policy!="model" or not mandatory_complete or not has_additional_tests:
        return False
    if not all(coverage.get(level) for level in GENERATED_LEVELS):
        return False
    if not any(m["status"]=="KILLED_WRONG_ANSWER" for m in mutants) or any(m["status"]=="UNRESOLVED" for m in mutants):
        return False
    recent=decisions[-3:]
    return len(recent)==3 and all(d.get("status")=="executed" and d.get("new_tests")==0 and d.get("new_kills")==0 for d in recent) and len({d.get("decision",{}).get("tool") for d in recent})>=2


@dataclass(frozen=True)
class PreparationLimits:
    wall_seconds: int = 600
    worker_calls: int = 256
    cases: int = 40
    mutants: int = 6
    model_steps: int = 8
    worker_seconds: float = 1.0
    matrix_calls: int = 0

    def validate(self):
        for name, lo, hi in (("wall_seconds", 1, 3600), ("worker_calls", 1, 2000),
                             ("cases", 1, 500), ("mutants", 1, 32), ("model_steps", 1, 100), ("matrix_calls", 0, 1000)):
            value = getattr(self, name)
            if type(value) is not int or not lo <= value <= hi:
                raise ValueError("Invalid preparation limit: " + name)
        if type(self.worker_seconds) not in (int, float) or not .05 <= self.worker_seconds <= 3:
            raise ValueError("Invalid worker seconds")
        return self


class StopPreparation(RuntimeError):
    pass


# A worker that failed to start (never the program it runs) may be retried a
# bounded number of times. Each retry is a new worker call against the same
# call and wall budgets, and the pause before it is spent from the wall budget.
INFRASTRUCTURE_RETRIES = 2
INFRASTRUCTURE_RETRY_DELAYS = (1.0, 3.0)


def engine_revision():
    base = Path(__file__).parent
    # Bind cached judgments to the actual source of the execution, comparison,
    # contracts, and preparation policy. Deliberately conservative invalidation.
    return digest({p.name: sha(p.read_text(encoding="utf-8"))
                   for p in sorted(base.glob("v4_*.py"))})


def _image_id(image):
    value = image if image is not None else configured_image()
    if type(value) is not str or not re.fullmatch(r"sha256:[a-f0-9]{64}", value):
        raise ValueError("Preparation requires a pinned worker image")
    return value


def _canonical(manifest, case):
    stdin = serialize(manifest, case)
    if parse_stdin(manifest, stdin) != case:
        raise ValueError("Case does not round trip")
    return stdin


def mutation_candidates(source, limit):
    """Diverse first-order AST mutations, not confirmed defects until replay."""
    tree = ast.parse(source)
    comparison = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
                  ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In}
    arithmetic = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add, ast.Div: ast.FloorDiv,
                  ast.FloorDiv: ast.Div, ast.Mod: ast.FloorDiv}
    boolean = {ast.And: ast.Or, ast.Or: ast.And}
    nodes = list(ast.walk(tree))
    accumulators={n.target.id for n in nodes if isinstance(n,ast.AugAssign)
                  and isinstance(n.target,ast.Name) and isinstance(n.op,(ast.Add,ast.Sub))}
    families = {}
    def offer(family, index, attr, slot, replacement, label):
        if len(families.setdefault(family, [])) < 128:
            families[family].append((index, attr, slot, replacement, label))
    for index,node in enumerate(nodes):
        if (isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name)
            and node.targets[0].id in accumulators and isinstance(node.value,ast.Constant) and type(node.value.value) is int
            and -100<=node.value.value<=100):
            for label,delta in (("initial_plus_one",1),("initial_minus_one",-1)):
                offer("initialization",index,"value",None,ast.Constant(node.value.value+delta),label)
        if isinstance(node,ast.Compare):
            for i,op in enumerate(node.ops):
                if type(op) in comparison:
                    offer("comparison",index,"ops",i,comparison[type(op)](),type(op).__name__+"_to_"+comparison[type(op)].__name__)
        if isinstance(node,ast.Compare) and len(node.ops)==1 and isinstance(node.ops[0],ast.In) and isinstance(node.left,ast.Constant) and type(node.left.value) is str and node.left.value:
            width=len(node.left.value)
            for name,sl in (("prefix",ast.Slice(upper=ast.Constant(width))),("suffix",ast.Slice(lower=ast.Constant(-width)))):
                offer("membership_position",index,"comparators",0,ast.Subscript(value=copy.deepcopy(node.comparators[0]),slice=sl,ctx=ast.Load()),"membership_"+name+"_only")
        if isinstance(node,ast.BoolOp) and type(node.op) in boolean:
            offer("boolean",index,"op",None,boolean[type(node.op)](),type(node.op).__name__+"_to_"+boolean[type(node.op)].__name__)
        if isinstance(node,(ast.BinOp,ast.AugAssign)) and type(node.op) in arithmetic:
            offer("arithmetic",index,"op",None,arithmetic[type(node.op)](),type(node.op).__name__+"_to_"+arithmetic[type(node.op)].__name__)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
            if node.func.id in ("min","max"):
                other="max" if node.func.id=="min" else "min"
                offer("aggregation",index,"func",None,ast.Name(id=other,ctx=ast.Load()),node.func.id+"_to_"+other)
            if node.func.id=="sum" and len(node.args)==1 and not node.keywords and not isinstance(node.args[0],ast.Starred):
                for name,sl in (("first",ast.Slice(lower=ast.Constant(1))),("last",ast.Slice(upper=ast.Constant(-1)))):
                    values=ast.Call(func=ast.Name(id="list",ctx=ast.Load()),args=[copy.deepcopy(node.args[0])],keywords=[])
                    offer("aggregation_omission",index,"args",0,ast.Subscript(value=values,slice=sl,ctx=ast.Load()),"sum_skip_"+name)
            if node.func.id=="range" and 1<=len(node.args)<=3 and not node.keywords and not any(isinstance(a,ast.Starred) for a in node.args):
                slot=0 if len(node.args)==1 else 1
                for delta,op in (("minus_one",ast.Sub()),("plus_one",ast.Add())):
                    offer("loop_bound",index,"args",slot,ast.BinOp(left=copy.deepcopy(node.args[slot]),op=op,right=ast.Constant(value=1)),"range_stop_"+delta)
                if len(node.args)>=2:
                    offer("loop_bound",index,"args",0,ast.BinOp(left=copy.deepcopy(node.args[0]),op=ast.Add(),right=ast.Constant(value=1)),"range_start_plus_one")
        if isinstance(node,ast.Subscript) and not isinstance(node.slice,(ast.Slice,ast.Tuple)) and isinstance(node.ctx,ast.Load):
            if isinstance(node.slice,(ast.Name,ast.BinOp,ast.Constant)) and not (isinstance(node.slice,ast.Constant) and type(node.slice.value) is not int):
                for delta,op in (("minus_one",ast.Sub()),("plus_one",ast.Add())):
                    offer("index",index,"slice",None,ast.BinOp(left=copy.deepcopy(node.slice),op=op,right=ast.Constant(value=1)),"index_"+delta)
        if isinstance(node,ast.Constant) and type(node.value) is int and -100<=node.value<=100:
            offer("literal",index,"value",None,node.value+1,"literal_plus_one")
            offer("literal",index,"value",None,node.value-1,"literal_minus_one")
        if isinstance(node,(ast.If,ast.While,ast.IfExp)):
            offer("condition",index,"test",None,ast.UnaryOp(op=ast.Not(),operand=copy.deepcopy(node.test)),"condition_negated")
    # Round-robin across different categories and then lines. A bounded number
    # of candidates should not be consumed by the first long expression.
    priority=("comparison","initialization","membership_position","aggregation_omission","loop_bound","index","arithmetic","aggregation","boolean","condition","literal")
    ordered=[]
    for offset in range(max((len(v) for v in families.values()),default=0)):
        for family in priority:
            values=families.get(family,[])
            if offset<len(values):
                ordered.append((family,values[offset]))
    output=[];seen={sha(ast.unparse(tree)+"\n")}
    for family,(index,attr,slot,replacement,label) in ordered:
        altered=copy.deepcopy(tree);target=list(ast.walk(altered))[index]
        if slot is None:setattr(target,attr,copy.deepcopy(replacement))
        else:getattr(target,attr)[slot]=copy.deepcopy(replacement)
        try:
            text=ast.unparse(ast.fix_missing_locations(altered))+"\n"
            compile(text,"<mutation-candidate>","exec")
        except (SyntaxError,ValueError,RecursionError,TypeError):
            continue
        identity=sha(text)
        if identity in seen or len(text.encode("utf-8"))>MAX_SOURCE:continue
        seen.add(identity)
        output.append({"id":identity,"source":text,"line":nodes[index].lineno,"change":label,
                       "family":family,"status":"UNRESOLVED","witness":None})
        if len(output)>=limit:break
    return output


class Session:
    def __init__(self, limits, image, run, cancel):
        self.limits = limits.validate()
        self.image = _image_id(image)
        self.run = run
        self.cancel = cancel if cancel is not None else threading.Event()
        self.started = time.monotonic()
        self.calls = []
        self.revision = engine_revision()

    def check(self, worker=False):
        if self.cancel.is_set():
            raise StopPreparation("cancelled")
        if self.remaining() <= 0:
            raise StopPreparation("wall_budget")
        if worker and len(self.calls) >= self.limits.worker_calls:
            raise StopPreparation("worker_budget")

    def remaining(self):
        return self.limits.wall_seconds - (time.monotonic() - self.started)

    def execute(self, source, stdin, trace_limit=0, seconds=None):
        """One observation of `source` on `stdin`, retrying only a worker that failed to start."""
        retries = 0
        while True:
            result = self._attempt(source, stdin, seconds, retries)
            if result.get("status") != "infrastructure_error":
                if retries:
                    result = {**result, "infrastructure_retries": retries}
                return result
            row = self.calls[-1]
            if not transient_infrastructure(result) or retries >= INFRASTRUCTURE_RETRIES:
                raise StopPreparation("worker_infrastructure_error")
            delay = INFRASTRUCTURE_RETRY_DELAYS[min(retries, len(INFRASTRUCTURE_RETRY_DELAYS) - 1)]
            try:
                self.check(worker=True)
                if self.remaining() <= delay:
                    raise StopPreparation("wall_budget")
            except StopPreparation as exc:
                if str(exc) == "cancelled":
                    raise
                # No budget left to repeat the call: the honest reason is still the failure.
                row["retry"] = "not_attempted_" + str(exc)
                raise StopPreparation("worker_infrastructure_error") from None
            row["retry"] = "retried"
            if self.cancel.wait(delay):
                raise StopPreparation("cancelled")
            retries += 1

    def _attempt(self, source, stdin, seconds, retry):
        self.check(worker=True)
        started = time.monotonic()
        row = {"source_sha256": sha(source), "input_sha256": sha(stdin)}
        if retry:
            row["retry_attempt"] = retry
        self.calls.append(row)
        try:
            result = self.run(source, stdin, trace_limit=0, mode="benchmark_uninstrumented",
                              seconds=self.limits.worker_seconds if seconds is None else seconds,
                              image=self.image, cancel=self.cancel)
            row.update(status=result.get("status"), image_id=result.get("image_id"),
                       cleanup_confirmed=result.get("cleanup_confirmed"),
                       output_sha256=sha(result["stdout"]) if isinstance(result.get("stdout"), str) else None)
            if result.get("status") == "infrastructure_error":
                row.update({k: result[k] for k in ("detail", "exit_code") if type(result.get(k)) in (str, int)})
            if result.get("status") == "cancelled":
                raise StopPreparation("cancelled")
            if result.get("image_id") != self.image or result.get("cleanup_confirmed") is not True:
                raise StopPreparation("worker_evidence_unavailable")
            if result.get("source_sha256") != row["source_sha256"] or result.get("input_sha256") != row["input_sha256"]:
                raise StopPreparation("worker_identity_mismatch")
            return result
        except StopPreparation:
            raise
        except Exception:
            row["status"] = "worker_call_failed"
            raise StopPreparation("worker_call_failed") from None
        finally:
            row["elapsed_ms"] = round((time.monotonic() - started) * 1000, 3)


def _case_summary(row):
    # A materialized input remains in the evidence store. Limit the model
    # projection globally, including branching nested records, not just the
    # first three items of each list independently.
    if len(row["stdin"].encode("utf-8")) <= 320 and len(json.dumps(row["case"],ensure_ascii=False).encode("utf-8")) <= 1024:
        return {"case": row["case"], "level": row["level"]}
    remaining=64
    def summarize(value):
        nonlocal remaining
        remaining-=1
        if isinstance(value,list):
            prefix=[]
            for item in value[:3]:
                if remaining<=0:break
                prefix.append(summarize(item))
            return {"length":len(value),"prefix":prefix}
        if isinstance(value,dict):
            result={}
            for key,item in value.items():
                if remaining<=0 or len(result)>=16:break
                result[key]=summarize(item)
            if len(result)<len(value):result["__omitted_fields"]=len(value)-len(result)
            return result
        if isinstance(value,str) and len(value)>64:
            return {"length":len(value),"prefix":value[:32]}
        return value
    projection=summarize(row["case"])
    if len(json.dumps(projection,ensure_ascii=False).encode("utf-8"))>4096:
        projection={"omitted":True,"reason":"summary_byte_budget"}
    return {"case_summary_not_a_valid_input":projection,"level":row["level"],
            "input_sha256":row["id"]}


# A kept test must leave the student run headroom: tracing and profiling add
# overhead, so a test on which the uninstrumented reference already needs more
# than this share of the worker limit cannot separate a correct solution from
# a slow one (938D: the correct solution became "inconclusive").
TIME_HEADROOM = 0.5
# Worker limits the trusted reference can reach on a generated case: time, and
# output size (825E: n = 10^5 labels printed for a 31-byte input).
RESOURCE_LIMITS = ("timeout", "output_limit")


def _beyond_headroom(result, seconds):
    sample = _reference_sample(result)
    return sample is not None and sample["execution_wall_ns"] > TIME_HEADROOM * seconds * 1e9


def _reference_sample(result):
    profile = result.get("profile", {})
    values = {name: profile.get(name) for name in ("execution_wall_ns", "execution_cpu_ns")}
    if profile.get("method") != "uninstrumented_execution" or any(
            type(value) is not int or not 0 <= value < 2**53 for value in values.values()):
        return None
    return values


def _reference_performance(rows):
    per_case = [median(s["execution_wall_ns"] for s in row["reference_samples"])
                for row in rows if row.get("reference_samples")]
    return {"measured_cases": len(per_case), "samples": sum(len(r.get("reference_samples", [])) for r in rows),
            "median_case_wall_ms": round(median(per_case) / 1e6, 4) if per_case else None,
            "slowest_case_wall_ms": round(max(per_case) / 1e6, 4) if per_case else None,
            "scope": "Primary reference compile and execution inside the pinned worker. No tracing or startup."}


def _decision_schema(targets, tools=TOOLS):
    return {"type": "object", "additionalProperties": False,
            "properties": {"tool": {"type": "string", "enum": list(tools)},
                           "target": {"type": "string", "enum": targets},
                           "reason": {"type": "string", "minLength": 1, "maxLength": 240},
                           "level": {"type": "string", "enum": list(GENERATED_LEVELS)},
                           "case": {"type": "object"}},
            "required": ["tool", "target", "reason"]}


def _model_candidates(package, decision, rng):
    manifest = package["manifest"]
    tool = decision["tool"]
    seed = rng.getrandbits(32)
    if tool == "targeted_case":
        if "case" not in decision or "level" in decision:
            raise ValueError("targeted_case requires only case")
        _canonical(manifest, decision["case"])
        yield decision["case"], "varied", seed
    elif tool == "boundary":
        if "case" in decision or "level" not in decision:
            raise ValueError("boundary requires only level")
        level = decision["level"]
        yield construct(manifest, seed, level), level, seed
    elif tool == "hypothesis":
        if "case" in decision or "level" in decision:
            raise ValueError("hypothesis has no case/level arguments")
        for case in hypothesis_cases(manifest, seed, 3):
            yield case, "varied", seed
    elif tool == "literal_boundaries":
        if "case" in decision or "level" in decision:
            raise ValueError("literal_boundaries has no case/level arguments")
        if type(manifest) is GrammarPlan:
            raise ValueError("Literal source boundaries have no native projection yet")
        if any(f["kind"]=="word" for f in manifest["fields"]):
            for proposal in structured.word_boundary_cases(package,seed):
                yield proposal["case"],"near_limits",seed
            return
        fields = manifest["fields"]
        if "repeat" in manifest or len(fields) != 1 or fields[0]["kind"] != "int":
            raise ValueError("Literal boundary strategy supports one scalar integer")
        field = fields[0]
        values = []
        for node in ast.walk(ast.parse(package["reference"])):
            if isinstance(node, ast.Constant) and type(node.value) is int:
                for value in (node.value - 1, node.value, node.value + 1):
                    if field["min"] <= value <= field["max"] and value not in values:
                        values.append(value)
        for value in values[:8]:
            yield {field["name"]: value}, "near_limits", seed
    elif tool == "pattern":
        if "case" in decision or "level" in decision:
            raise ValueError("pattern has no case/level arguments")
        if type(manifest) is GrammarPlan:
            raise ValueError("Reviewed flat list patterns have no native projection yet")
        patterns = package["test_plan"]["patterns"]
        if not patterns:
            raise ValueError("No reviewed list patterns")
        yield construct(manifest, seed, "varied", patterns), "varied", seed


def _ask(provider, task, data, schema, session):
    session.check()
    response = bounded_propose(provider, task, data, schema, cancel=session.cancel,
                               deadline=min(105, session.remaining()))
    session.check()
    return validated_result(response, schema)


def _fill_decision(provider, decision, data, manifest, session):
    # Tool choice and typed arguments are separate calls when the model omits
    # them. A valid tool choice is never an executable host command.
    if decision["tool"] == "targeted_case" and "case" not in decision:
        schema = {"type": "object", "additionalProperties": False,
                  "properties": {"case": case_schema(manifest)}, "required": ["case"]}
        response = _ask(provider, "preparation_case", {**data, "decision": decision,
                        "instruction": "Return one concrete legal case matching the schema. Do not return a tool or an expected output."}, schema, session)
        decision = {**decision, "case": response["case"]}
    if decision["tool"] == "boundary" and "level" not in decision:
        schema = {"type": "object", "properties": {"level": {"type": "string", "enum": list(GENERATED_LEVELS)}},
                  "required": ["level"], "additionalProperties": False}
        response = _ask(provider, "preparation_case", {**data, "decision": decision}, schema, session)
        decision = {**decision, "level": response["level"]}
    return decision


def _semantic_mutant(provider, data, decision, source, candidates, session):
    lines = source.splitlines(keepends=True)
    schema = {"type": "object", "additionalProperties": False,
              "properties": {"line": {"type": "integer", "minimum": 1, "maximum": len(lines)},
                             "replacement": {"type": "string", "minLength": 1, "maxLength": 512},
                             "reason": {"type": "string", "minLength": 1, "maxLength": 240}},
              "required": ["line", "replacement", "reason"]}
    proposal = _ask(provider, "preparation_mutant",
                    {**data, "decision": decision, "numbered_reference": [f"{i+1}: {line.rstrip()}" for i, line in enumerate(lines)],
                     "instruction": "Propose one plausible wrong logical edit to one reference line, with its original indentation; no new import or extra lines."}, schema, session)
    replacement = proposal["replacement"]
    if "\n" in replacement or "\r" in replacement:
        raise ValueError("Mutation must replace exactly one line")
    index = proposal["line"] - 1
    altered = lines[:]
    altered[index] = replacement + ("\n" if lines[index].endswith("\n") else "")
    text = "".join(altered)
    if len(text.encode("utf-8")) > MAX_SOURCE or text == source:
        raise ValueError("Mutation unchanged or too large")
    old_ast, new_ast = ast.parse(source), ast.parse(text)
    imports = lambda tree: [ast.dump(n, include_attributes=False) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    if imports(old_ast) != imports(new_ast) or ast.dump(old_ast) == ast.dump(new_ast):
        raise ValueError("Mutation must change logic without changing imports")
    compile(text, "<semantic-mutation>", "exec")
    identity = sha(text)
    if identity in {m["id"] for m in candidates}:
        raise ValueError("Duplicate mutation")
    return {"id": identity, "source": text, "line": proposal["line"], "change": "model_single_line",
            "hypothesis": proposal["reason"], "family": "model_semantic", "status": "UNRESOLVED", "witness": None}


def prepare(package, *, limits=PreparationLimits(), seed=2026, provider=None,
            run=execute_stdio, image=None, cancel=None, resume=None, checkpoint=None, knowledge_context=None,
            policy="model"):
    """Build a private archive. Public admission remains the reviewed legacy contract."""
    return _prepare_core(package,limits=limits,seed=seed,provider=provider,run=run,image=image,cancel=cancel,
                         resume=resume,checkpoint=checkpoint,knowledge_context=knowledge_context,policy=policy)

def _prepare_core(package, *, limits, seed, provider, run, image, cancel, resume, checkpoint,
                  knowledge_context=None, policy="model"):
    validate_package(package)
    if "catalog" not in package or "test_plan" not in package:
        raise ValueError("Preparation requires a reviewed catalog package")
    manifest=package["manifest"]
    planning_package=package
    oracle_kwargs={}
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise ValueError("Invalid seed")
    if policy not in PREPARATION_POLICIES:
        raise ValueError("Unknown preparation policy")
    if policy == "fixed" and provider is not None:
        raise ValueError("Fixed policy does not use a model provider")
    mutation_feedback = policy != "without_mutation_feedback"
    action_origin = "reference_derived" if policy == "fixed" else "model_guided"
    session = Session(limits, image, run, cancel)
    rng = random.Random(seed)
    reference = package["reference"]
    rows, decisions, matrix, relations = [], [], [], []
    seen = set()
    stats = {"invalid": 0, "duplicate": 0}
    # Generated cases the trusted reference cannot finish within the worker
    # time limit: outside execution capacity (owner capacity policy,
    # 2026-11-29, applied to time), recorded, never a student verdict.
    time_capacity = []
    candidates = mutation_candidates(reference, max(1, limits.mutants - 2))
    mandatory = {sha(_canonical(manifest, row["case"]))
                 for row in [*package["controls"], *package["test_plan"].get("fixed", [])]}
    if limits.cases < len(mandatory):
        raise ValueError("Case budget smaller than mandatory saved tests")
    published = set()
    intake=package.get("intake",{})
    if intake.get("kind")=="codeforces":
        for sample in intake.get("samples",[]):
            try:
                case=parse_stdin(manifest,sample["stdin"])
                for control in package["controls"]:
                    if case==control["case"] and judge_output(package,case,control["expected"],sample["stdout"])["status"]=="accepted":
                        published.add(sha(_canonical(manifest,case)))
            except (ValueError,TypeError,KeyError):continue
    stop = "planned_steps_finished"
    model_errors = 0
    model_successes = 0
    prior_workers = []
    knowledge = copy.deepcopy(knowledge_context if knowledge_context is not None else knowledge_context_for(package))
    matrix_stop = "not_requested"
    matrix_extra_calls = 0
    context_info = {"status": "not_run"}
    phase = "oracle_and_boundaries"
    if resume is not None:
        _validate_artifact_core(package, resume, session.image, allow_partial=True)
        if resume["stop_reason"] in ("oracle_unavailable", "reference_not_stable", "environment_changed", "reviewed_relation_conflict"):
            raise ValueError("Resolve the oracle or environment conflict before restarting")
        if len(resume["tests"]) > limits.cases or len(resume["mutants"]) > limits.mutants:
            raise ValueError("New limits are smaller than the checkpoint")
        if resume["seed"] != seed or resume.get("policy", "model") != policy:
            raise ValueError("Resume must retain the same seed and policy")
        rows = copy.deepcopy(resume["tests"])
        decisions = copy.deepcopy(resume["decisions"])
        matrix = copy.deepcopy(resume["observations"])
        relations = copy.deepcopy(resume.get("relations", []))
        candidates = copy.deepcopy(resume["mutants"])
        prior_workers = copy.deepcopy(resume["workers"])
        seen = {r["id"] for r in rows}
        stats = {k: resume["quality"][k] for k in stats}
        time_capacity = list(resume["quality"].get("reference_time_capacity_cases", []))
        model_successes = resume["quality"]["model_successes"]
        model_errors = resume["quality"]["model_errors"]
        rng = random.Random(seed ^ len(decisions) ^ len(prior_workers))
        # Historical decisions retain the old evidence IDs; new actions use
        # a fresh retrieval snapshot so withdrawn evidence is not reintroduced.

    def snapshot(reason, finished=False):
        covered=quality.coverage(manifest,rows)
        selection = select_suite(rows, candidates, matrix, relations, LEVELS, manifest=manifest)
        planned = model_successes > 0 or (policy == "fixed" and any(d.get("status") == "executed" for d in decisions))
        return {
            "version": VERSION, "package_sha256": digest(package), "problem_id": package["manifest"]["id"],
            "engine_revision": session.revision, "image_id": session.image, "seed": seed,
            "limits": asdict(limits), "model": getattr(provider, "model", None), "policy": policy,
            "tool_versions": {"hypothesis": importlib.metadata.version("hypothesis"),
                              "z3": __import__("z3").get_version_string() if symbolic.available() else None},
            "status": "completed" if finished and reason == "planned_steps_finished" and planned and mandatory <= seen else "partial",
            "stop_reason": reason, "phase": "finished" if finished else phase, "scope": SCOPE, "tests": rows,
            "core": selection["core"], "extended": selection["extended"],
            "suite_selection": selection, "knowledge_context": knowledge,
            "mutants": candidates, "observations": matrix, "decisions": decisions,
            "relations": relations,
            "workers": prior_workers + session.calls,
            "quality": {**stats, "mandatory_complete": mandatory <= seen,
                        "reference_time_capacity_cases": list(time_capacity),
                        "levels": {level: sum(r["level"] == level for r in rows) for level in LEVELS},
                        "coverage_levels":covered,
                        "coverage_definition":quality.COVERAGE_DEFINITION,
                        "coverage_scope":"minimum/maximum from actual input extents; other levels from generation strategy; overlapping coverage, not test count",
                        "finite_body_coverage":quality.finite_coverage(manifest,rows),
                        "relation_observations":quality.relation_summary(relations),
                        "mutation_families":quality.mutation_summary(candidates),
                        "local_observation_summary":quality.action_summary(decisions),
                        "dedup_resamples":sum(d.get("dedup_resamples",0) for d in decisions),
                        "dedup_recovered_actions":sum(d.get("dedup_recovered",False) for d in decisions),
                        "knowledge_review_eligible":bool(finished and reason=="planned_steps_finished" and planned and mandatory<=seen),
                        "model_successes": model_successes, "model_errors": model_errors,
                        "productive_model_actions": sum(d.get("status")=="executed" and bool(d.get("new_tests") or d.get("new_kills")) for d in decisions) if policy!="fixed" else 0,
                        "no_progress_model_actions": sum(d.get("status")=="executed" and not d.get("new_tests") and not d.get("new_kills") for d in decisions) if policy!="fixed" else 0,
                        "missing_generated_levels": [level for level in GENERATED_LEVELS if not covered[level]],
                        "matrix_unknown_pairs": selection["unknown_pairs"],
                        "confirmed_wrong_answer_mutants": sum(m["status"] == "KILLED_WRONG_ANSWER" for m in candidates),
                        "unresolved_mutants": sum(m["status"] == "UNRESOLVED" for m in candidates),
                        "relation_candidates": sum(rel["authority"] == "unreviewed_candidate" for rel in relations),
                        "reviewed_relation_observations": sum(rel["authority"] == "owner_reviewed_logic_contract" for rel in relations),
                        "reviewed_property_observations": sum(len(r["reviewed_properties"]) for r in rows),
                        "matrix_scope": "complete resolved matrix" if selection["unknown_pairs"] == 0 else "sparse; unobserved or inconclusive pairs are unknown",
                        "matrix_extra_calls": matrix_extra_calls, "matrix_stop": matrix_stop,
                        "resolved_pairs": selection["resolved_pairs"], "possible_pairs": selection["possible_pairs"],
                        "known_mutants_preserved": selection["covered_confirmed_mutants"],
                        "knowledge_records": len(knowledge["reviewed_observations"]),
                        "context_selection": context_info,
                        "reference_performance": _reference_performance(rows),
                        "publication": "not_evaluated"},
        }

    def save_checkpoint():
        if checkpoint is not None:
            checkpoint(snapshot("running_checkpoint"))

    def probe(row, mutant, *, expand=False):
        session.check()
        if mutant["status"] != "UNRESOLVED" and not expand:
            return
        if any(o["test_id"] == row["id"] and o["mutant_id"] == mutant["id"] and
               (o["outcome"] == "match" or (o["outcome"] == "wrong_answer" and o.get("reproduced") is True)) for o in matrix):
            return
        actual = session.execute(mutant["source"], row["stdin"])
        status = actual.get("status")
        if status == "ok":
            status = {"accepted": "match", "rejected": "wrong_answer",
                      "unavailable": "inconclusive"}[judge_output(package, row["case"], actual.get("stdout"), row["expected"])["status"]]
        obs = {"test_id": row["id"], "mutant_id": mutant["id"], "outcome": status}
        matrix.append(obs)
        if status == "wrong_answer":
            confirmation = session.execute(mutant["source"], row["stdin"])
            confirmed = confirmation.get("status") == "ok" and confirmation.get("stdout") == actual.get("stdout")
            obs["reproduced"] = confirmed
            if confirmed:
                if mutant["status"] == "UNRESOLVED":
                    mutant.update(status="KILLED_WRONG_ANSWER", witness=row["id"])
                obs["actual"] = actual["stdout"]

    def add(case, origin, level, strategy, seed=None, preferred_target=None):
        session.check()
        try:
            stdin = _canonical(manifest, case)
        except (ValueError, TypeError, KeyError, OverflowError):
            stats["invalid"] += 1
            return "invalid"
        key = sha(stdin)
        if key in seen:
            stats["duplicate"] += 1
            return "duplicate"
        if len(rows) >= limits.cases:
            if phase in ("adaptive_search","quality_refinement"):return "case_budget_deferred"
            raise StopPreparation("case_budget")
        if phase in ("adaptive_search","quality_refinement") and limits.matrix_calls:
            # Reserve enough global worker calls to resolve current and proposed
            # pairs conservatively (two calls for a reproducible mismatch).
            unresolved_pairs=select_suite(rows,candidates,matrix,relations,LEVELS,manifest=manifest)["unknown_pairs"]
            required=2*(1+int("reference_alt" in package))+2*(unresolved_pairs+len(candidates))
            if limits.worker_calls-len(session.calls)<required:
                return "matrix_capacity_deferred"
            if limits.matrix_calls-matrix_extra_calls<2*(unresolved_pairs+len(candidates)):
                return "matrix_capacity_deferred"
        if key in published:
            origin,level="published","published"
        # Repeat complete oracle (including known controls and alternative reference).
        first = oracle(package, stdin, session.execute, case=case, **oracle_kwargs)
        optional = key not in published and key not in mandatory
        if optional and (first.get("status") in RESOURCE_LIMITS or
                         (first.get("status") == "ok" and _beyond_headroom(first, limits.worker_seconds))):
            time_capacity.append(key)
            return "reference_time_capacity"
        if first.get("status") != "ok":
            raise StopPreparation("oracle_unavailable")
        second = oracle(package, stdin, session.execute, case=case, **oracle_kwargs)
        if optional and (second.get("status") in RESOURCE_LIMITS or
                         (second.get("status") == "ok" and _beyond_headroom(second, limits.worker_seconds))):
            time_capacity.append(key)
            return "reference_time_capacity"
        if second.get("status") != "ok":
            raise StopPreparation("oracle_unavailable")
        expected = first.get("stdout")
        if not isinstance(expected, str) or expected != second.get("stdout"):
            raise StopPreparation("reference_not_stable")
        if judge_output(package, case, expected, expected)["status"] != "accepted":
            raise StopPreparation("oracle_unavailable")
        row = {"id": key, "case": case, "stdin": stdin, "expected": expected,
               "origin": origin, "level": level, "strategy": strategy, "seed": seed,
               "mandatory": key in mandatory, "reference_repetitions": 2,
               "reference_samples": [sample for result in (first, second) if (sample := _reference_sample(result)) is not None],
               "reviewed_properties": property_observations(package, case, expected)}
        rows.append(row)
        seen.add(key)
        save_checkpoint()
        # Already killed candidates are skipped. Missing matrix entries are unknown.
        survivors = sorted((m for m in candidates if m["status"] == "UNRESOLVED"),
                           key=lambda m: m["id"] != preferred_target)
        if mutation_feedback:
            for mutant in survivors:
                probe(row, mutant)
        save_checkpoint()
        return "accepted"

    def context_selection():
        """DE-21: statement answers, dense values and reference steps choose a few more inputs.
        One isolated batch observation ranks candidates; every pick still passes add()."""
        nonlocal context_info
        from . import v4_context_tests as ctx
        reserve = 1 if (provider is not None or policy == "fixed") else 0
        slots = min(ctx.CONTEXT_PICKS, limits.cases - len(rows) - reserve)
        if slots <= 0:
            context_info = {"status": "no_case_slots"}
            return
        per_case = 2 * (1 + int("reference_alt" in package)) + sum(m["status"] == "UNRESOLVED" for m in candidates)
        if limits.worker_calls - len(session.calls) < 1 + per_case:
            context_info = {"status": "no_worker_capacity"}
            return
        literals = ctx.statement_literals(manifest.get("statement", "") if isinstance(manifest, dict) else "")
        known = [r["stdin"] for r in sorted(rows, key=lambda r: len(r["stdin"]))
                 if len(r["stdin"].encode("utf-8")) <= ctx.MAX_CANDIDATE_BYTES]
        offered = [c for c in ctx.candidate_cases(manifest, ctx.candidate_seed(seed)) if sha(c["stdin"]) not in seen]
        batch, size = [], 0
        for text in known + [c["stdin"] for c in offered]:
            if size + len(text.encode("utf-8")) > ctx.MAX_BATCH_BYTES:
                break
            batch.append(text)
            size += len(text.encode("utf-8"))
        if not offered or not batch:
            context_info = {"status": "no_candidates", "statement_answers": literals}
            return
        try:
            result = session.execute(ctx.PROBE_SOURCE, ctx.probe_request(reference, batch, ctx.PROBE_SECONDS),
                                     seconds=ctx.PROBE_SECONDS)
        except StopPreparation as exc:
            if str(exc) in ("cancelled", "wall_budget"):
                raise
            context_info = {"status": "probe_unavailable", "detail": str(exc), "statement_answers": literals}
            return
        observed = ctx.read_probe(result, len(batch))
        if observed is None:
            context_info = {"status": "probe_unavailable", "detail": str(result.get("status")), "statement_answers": literals}
            return
        by_text = dict(zip(batch, observed))
        baseline = [by_text[text] for text in known if text in by_text]
        pool = [{**c, "probe": by_text[c["stdin"]]} for c in offered if c["stdin"] in by_text]
        picks, report = ctx.choose(reference, literals, baseline, pool, slots)
        added = []
        for pick in picks:
            outcome = add(pick["case"], "reference_derived", "varied", "context_" + pick["reason"], seed)
            added.append({"reason": pick["reason"], "kind": pick["kind"], "new_steps": pick["new_steps"],
                          "input_sha256": sha(pick["stdin"]), "outcome": outcome})
        context_info = {"status": "completed", "probed_inputs": len(observed), "candidates": len(offered),
                        "baseline_probed": len(baseline), **report, "picks": added,
                        "scope": "Selection only: each pick is judged by the reviewed oracle like any other test."}
        save_checkpoint()

    matrix_attempted=set()
    def complete_matrix():
        nonlocal phase,matrix_extra_calls,matrix_stop
        phase="mutation_matrix"
        matrix_stop="complete_scan"
        try:
            ordered=sorted(rows,key=lambda row:(not row["mandatory"],row["level"]!="near_limits",len(row["stdin"].encode("utf-8")),row["id"]))
            resolved={(o["test_id"],o["mutant_id"]) for o in matrix if o["outcome"]=="match" or (o["outcome"]=="wrong_answer" and o.get("reproduced") is True)}
            for row in ordered:
                for mutant in candidates:
                    pair=(row["id"],mutant["id"])
                    if pair in resolved or pair in matrix_attempted:continue
                    session.check()
                    if matrix_extra_calls+2>limits.matrix_calls or len(session.calls)+2>limits.worker_calls:
                        matrix_stop="matrix_worker_budget";return
                    matrix_attempted.add(pair)
                    before=len(session.calls)
                    try:probe(row,mutant,expand=True)
                    finally:matrix_extra_calls+=len(session.calls)-before
                    save_checkpoint()
            if select_suite(rows,candidates,matrix,relations,LEVELS,manifest=manifest)["unknown_pairs"]:
                matrix_stop="inconclusive_pairs"
        except StopPreparation as exc:
            matrix_stop=str(exc)
            if matrix_stop!="wall_budget":raise
        finally:save_checkpoint()

    try:
        save_checkpoint()
        # A checkpoint may have stopped between validating a test and probing
        # all candidates. Resume only the missing/undecided pairs.
        if resume is not None and mutation_feedback:
            for row in rows:
                for mutant in candidates:
                    probe(row, mutant)
            save_checkpoint()
        # Mandatory controls are never displaced by quality refinement. On
        # resume, do not re-propose already materialized deterministic cases.
        for proposal in plan(planning_package, seed, 0, "catalog"):
            if sha(_canonical(manifest,proposal["case"])) not in seen:
                add(proposal["case"],proposal["origin"],proposal["level"],proposal["strategy"],proposal.get("seed"))
        if resume is not None and limits.matrix_calls:
            complete_matrix()
        phase="oracle_and_boundaries"
        for level in GENERATED_LEVELS:
            if quality.coverage(manifest,rows)[level]:continue
            for _ in range(12):
                case_seed=rng.getrandbits(32)
                case=construct(manifest,case_seed,level,package["test_plan"]["patterns"])
                if sha(_canonical(manifest,case)) in seen:continue
                if add(case,"reference_derived",level,"catalog",case_seed)=="accepted":break
        phase="quality_refinement"
        for proposal in structured.edge_topology_cases(planning_package,seed):
            if sha(_canonical(manifest,proposal["case"])) not in seen:
                add(proposal["case"],"reference_derived","varied",proposal["kind"],seed)
        for case in quality.finite_cases(manifest,rows):
            if quality.identity(manifest,case) not in seen:
                add(case,"reference_derived","varied","finite_body_coverage",seed)
        for proposal in structured.word_boundary_cases(planning_package,seed):
            if sha(_canonical(manifest,proposal["case"])) not in seen:
                add(proposal["case"],"reference_derived","near_limits",proposal["kind"],seed)
        phase = "structure_and_relations"
        save_checkpoint()
        # Reviewed relations seed additional legal, independently executed pairs.
        # Do not allow a reviewed relation to conflict with the reference.
        reviewed_relations = package.get("logic_contract", {}).get("relations", []) if policy != "without_relations" else []
        for rule in reviewed_relations:
            count = 0
            for row in list(rows):
                try:
                    transformed = transform(rule, row["case"])
                    follow = sha(_canonical(manifest, transformed))
                except (ValueError, TypeError, KeyError, OverflowError):
                    continue
                if follow == row["id"] or any(rel.get("rule_id") == rule["id"] and rel["source_test"] == row["id"] and rel["followup_test"] == follow for rel in relations):
                    continue
                add(transformed, "reviewed_contract", "varied", "reviewed_relation", seed)
                target_row = next(r for r in rows if r["id"] == follow)
                observed = relation_observation(package, rule, row, target_row)
                if observed["reference_observation"] != "accepted":
                    raise StopPreparation("reviewed_relation_conflict")
                relations.append(observed)
                save_checkpoint()
                count += 1
                if count >= 2:
                    break
        # A small deterministic graph safeguard complements, not replaces,
        # the local planner. Reserve capacity for its subsequent decisions.
        for proposal in structured.competing_graph_cases(planning_package,seed):
            if sha(_canonical(manifest,proposal["case"])) in seen:continue
            alive_count=sum(m["status"]=="UNRESOLVED" for m in candidates)
            needed=2*(1+int("reference_alt" in package))+2*alive_count+8
            if len(rows)+1>=limits.cases or limits.worker_calls-len(session.calls)<needed or session.remaining()<5:
                break
            add(proposal["case"],"reference_derived","varied","competing_graph_routes",seed)
        def probe_repeated_relations(max_new=1, preferred_target=None, selected_by_model=False):
            if "repeat" not in manifest or "checker" in package or policy in ("without_relations","fixed"):return []
            added=[]
            # Only one observation per hypothesis family per artifact; a
            # negative observation is evidence, not a reason to delete it.
            for proposal in quality.relation_proposals(manifest,list(rows),relations):
                if any(r["kind"]==proposal["kind"] for r in relations):continue
                base=proposal["source"];case=proposal["case"];follow=proposal["follow"]
                outcome="already_observed" if follow in seen else add(case,"model_guided" if selected_by_model else "reference_derived","varied","metamorphic_probe",seed,preferred_target)
                target=next((r for r in rows if r["id"]==follow),None)
                if target is None:continue
                relation={"kind":proposal["kind"],"field":"cases","source_test":base["id"],"followup_test":follow,
                          "reference_observation":judge_output(package,case,target["expected"],proposal["predicted"])["status"],
                          "authority":"unreviewed_candidate","student_verdict_allowed":False,
                          **{k:proposal[k] for k in ("columns","addend_test") if k in proposal}}
                relations.append(relation)
                added.append({**relation,"outcome":outcome})
                save_checkpoint()
                if len(added)>=max_new:break
            return added
        phase="quality_refinement"
        context_selection()
        # Preserve existing line-wise relation warmup; aggregate cases get
        # a bounded set of different hypotheses, not an unbounded scan.
        if "repeat" in manifest:
            aggregate=any(r["case"]["t"]>1 and quality._integer_output(r) is not None for r in rows)
            probe_repeated_relations(3 if aggregate else 1)
        if limits.matrix_calls and mutation_feedback and policy=="model" and len(candidates)<limits.mutants-1:
            families={m["family"] for m in candidates}
            known={m["id"] for m in candidates}
            pool=[m for m in mutation_candidates(reference,limits.mutants*4) if m["id"] not in known]
            pool.sort(key=lambda m:m["family"] in families)
            unknown=select_suite(rows,candidates,matrix,relations,LEVELS,manifest=manifest)["unknown_pairs"]
            # A model still has room to propose a new mutation; never consume
            # the remaining matrix capacity just to maximize mutation count.
            if pool and 2*(unknown+len(rows))+8<=min(limits.worker_calls-len(session.calls),limits.matrix_calls-matrix_extra_calls):
                extra=pool[0]
                candidates.append(extra)
                for row in rows:
                    probe(row,extra)
                    if extra["status"]!="UNRESOLVED":break
                save_checkpoint()
        # Real tool selection is driven by the local model, not a fixed sequence
        # of all tools. The deterministic warm-up protects known controls.
        phase = "adaptive_search"
        save_checkpoint()
        if provider is None and policy != "fixed":
            stop = "local_model_not_requested"
        else:
            for index in range(limits.model_steps):
                session.check()
                alive = [m for m in candidates if mutation_feedback and m["status"] == "UNRESOLVED"]
                targets = ["general", *[m["id"] for m in alive]]
                available = ["targeted_case", "boundary", "hypothesis"]
                if package["test_plan"]["patterns"]:
                    available.append("pattern")
                if (symbolic.scalar_field(package) or any(f["kind"]=="word" for f in manifest["fields"])):
                    available.append("literal_boundaries")
                if policy != "without_solver" and symbolic.supports(package):
                    available.append("symbolic_predicate")
                if structured.supported(planning_package):
                    available.append("structured_cases")
                if mutation_feedback and policy != "fixed" and len(candidates) < limits.mutants and (not limits.matrix_calls or 2*(len(rows)+select_suite(rows,candidates,matrix,relations,LEVELS,manifest=manifest)["unknown_pairs"]) <= min(limits.worker_calls-len(session.calls),limits.matrix_calls-matrix_extra_calls)):
                    available.append("semantic_mutation")
                if alive and policy != "fixed" and manifest.get("schema_version") == 2:
                    available.append("hypothesis_target")
                if policy not in ("without_relations", "fixed") and "checker" not in package and (
                    ("repeat" in manifest and any(quality.relation_proposals(manifest,rows,relations))) or
                    ("repeat" not in manifest and any(f["kind"] == "ints" and not (f.get("sorted") or f.get("descending")) for f in manifest["fields"]))):
                    available.append("metamorphic_probe")
                # Keep the model in control, but avoid repeatedly choosing an
                # exhausted strategy for the same target if alternatives exist.
                recent = [r for r in decisions[-3:] if r.get("status") == "rejected_or_unavailable" or
                          (r.get("status") == "executed" and not r.get("new_tests") and not r.get("new_kills"))]
                discouraged = {r.get("decision", {}).get("tool") for r in recent}
                alternatives = [tool for tool in available if tool not in discouraged]
                if policy != "fixed":
                    available = alternatives or available
                schema = _decision_schema(targets, available)
                record = {"step": len(decisions) + 1, "before_tests": len(rows),
                          "before_killed": sum(m["status"] == "KILLED_WRONG_ANSWER" for m in candidates),
                          "available_targets": targets, "available_tools": available,
                          "knowledge_ids": [x["evidence_id"] for x in knowledge["reviewed_observations"]]}
                decisions.append(record)
                data = {"manifest": package["manifest"], "reference": reference,
                        "survivors": [{k: m[k] for k in ("id", "line", "change")} for m in alive],
                        "observed_cases": [_case_summary(r) for r in rows[-8:]],
                        "seen_input_ids": [r["id"] for r in rows[-16:]],
                        "finite_body_coverage":quality.finite_coverage(manifest,rows),
                        "relation_observations":quality.relation_summary(relations),
                        "mutation_families":quality.mutation_summary(candidates),
                        "current_run_observations":quality.action_summary(decisions),
                        "quality_gaps": {"missing_levels":[level for level in GENERATED_LEVELS if not quality.coverage(manifest,rows)[level]],
                                         "unknown_pairs":select_suite(rows,candidates,matrix,relations,LEVELS,manifest=manifest)["unknown_pairs"],
                                         "remaining_worker_calls":limits.worker_calls-len(session.calls),
                                         "remaining_case_slots":limits.cases-len(rows)},
                        "patterns_available": bool(package["test_plan"]["patterns"]),
                        "mutant_slots": limits.mutants - len(candidates) if mutation_feedback else 0, "allowed_tools": available,
                        "retrieved_knowledge": knowledge,
                        "recent_feedback": [{k: r[k] for k in ("decision", "status", "detail", "outcomes", "new_tests", "new_kills") if k in r} for r in decisions[-4:-1]],
                        "instruction": "Choose one tool to discover a distinct legal input or a plausible new logical mutant. Target a surviving edit if useful. Use semantic_mutation only if mutant_slots > 0. literal_boundaries targets scalar integer constants or word-length comparisons (including repeated words). For targeted_case propose only a small fully specified legal input; list/matrix lengths must exactly match dependent fields. For large arrays or matrices choose boundary, pattern, or hypothesis instead of writing the full list. If case is omitted a separate argument request follows. boundary needs level. hypothesis/pattern need no extra argument. hypothesis_target searches for a surviving mutant using a concrete differential predicate (select its ID). symbolic_predicate solves supported scalar input predicates including multiple integers; target a surviving mutant to seek a predicate difference. structured_cases proposes deterministic array, matrix, string or repeated-case patterns; no extra arguments. metamorphic_probe explores list reorderings or repeated-row output relations; equality/additivity is a hypothesis, not assumed. Prefer missing finite combinations or a new mutation family over already represented tests. No expected outputs. Avoid duplicates and use recent_feedback."}
                started = time.monotonic()
                try:
                    if policy == "fixed":
                        order = ("boundary", "hypothesis", "structured_cases", "pattern", "literal_boundaries", "symbolic_predicate")
                        supported = [tool for tool in order if tool in available]
                        tool = supported[index % len(supported)] if supported else "hypothesis"
                        proposal = {"tool": tool, "target": "general", "reason": "predefined rule order"}
                        if tool == "boundary":
                            proposal["level"] = GENERATED_LEVELS[index % len(GENERATED_LEVELS)]
                    else:
                        proposal = _ask(provider, "preparation_plan", data, schema, session)
                        record["decision"] = proposal
                        proposal = _fill_decision(provider, proposal, data, manifest, session)
                    record["decision"] = proposal
                    record["outcomes"] = []
                    if proposal["tool"] == "semantic_mutation":
                        if len(candidates) >= limits.mutants:
                            raise ValueError("Mutation candidate budget exhausted")
                        mutant = _semantic_mutant(provider, data, proposal, reference, candidates, session)
                        candidates.append(mutant)
                        record["mutant_id"] = mutant["id"]
                        save_checkpoint()
                        for row in rows:
                            probe(row, mutant)
                            if mutant["status"] != "UNRESOLVED":
                                break
                        record["outcomes"].append(mutant["status"])
                    elif proposal["tool"] == "hypothesis_target":
                        from hypothesis import find, settings, Phase
                        from hypothesis.errors import NoSuchExample, Unsatisfiable
                        from .v4_spec_v2 import strategy
                        target = next((m for m in alive if m["id"] == proposal["target"]), None)
                        if target is None:
                            raise ValueError("A surviving mutation target is required")
                        def violates(case):
                            add(case, "model_guided", "varied", "hypothesis_target", preferred_target=target["id"])
                            return target["witness"] == sha(_canonical(manifest, case))
                        try:
                            found = find(strategy(manifest), violates, settings=settings(max_examples=12,
                                         database=None, deadline=None, phases=(Phase.generate,)), random=rng)
                            record["outcomes"].append({"witness": sha(_canonical(manifest, found))})
                        except (NoSuchExample, Unsatisfiable):
                            record["outcomes"].append("no_witness_in_budget")
                    elif proposal["tool"] == "symbolic_predicate":
                        target_mutant = next((m for m in alive if m["id"] == proposal["target"]), None)
                        generated = symbolic.proposals(package, [r["case"] for r in rows],
                                                       target_source=target_mutant["source"] if target_mutant else None)
                        for target in generated:
                            outcome = add(target["case"], action_origin, "near_limits",
                                          "symbolic_predicate", preferred_target=proposal["target"])
                            record["outcomes"].append({**target, "outcome": outcome})
                    elif proposal["tool"] == "structured_cases":
                        for generated in structured.proposals(planning_package, rng.getrandbits(32), max_cases=6):
                            outcome = add(generated["case"], action_origin, "varied", "structured_cases",
                                          preferred_target=proposal["target"])
                            record["outcomes"].append({"kind":generated["kind"], "field":generated["field"], "outcome":outcome})
                    elif proposal["tool"]=="metamorphic_probe" and "repeat" in manifest:
                        observed=probe_repeated_relations(1,proposal["target"],True)
                        if not observed:raise ValueError("No new legal repeated-row relation within budget")
                        record["outcomes"].extend(observed)
                    elif proposal["tool"] == "metamorphic_probe":
                        # Reordering is a hypothesis only. Both inputs receive
                        # independent verified oracle results; only the normal
                        # reviewed oracle may judge a student's output.
                        fields = [f for f in manifest["fields"] if f["kind"] == "ints" and not (f.get("sorted") or f.get("descending"))]
                        selected = None
                        for row in reversed(rows):
                            for field in fields:
                                name = field["name"]
                                values = row["case"][name]
                                transformed = {**row["case"], name: list(reversed(values))}
                                if transformed == row["case"]:
                                    continue
                                try:
                                    follow = sha(_canonical(manifest, transformed))
                                except ValueError:
                                    continue
                                if any(rel["source_test"] == row["id"] and rel["followup_test"] == follow for rel in relations):
                                    continue
                                selected = row, transformed, follow, name
                                break
                            if selected:
                                break
                        if selected is None:
                            raise ValueError("No new legal list reordering")
                        row, transformed, follow, field = selected
                        outcome = add(transformed, "model_guided", "varied", "metamorphic_probe", preferred_target=proposal["target"])
                        target_row = next((r for r in rows if r["id"] == follow), None)
                        if target_row is None:
                            raise ValueError("Follow-up not validated")
                        observed = judge_output(package, transformed, target_row["expected"], row["expected"])["status"]
                        relation = {"kind": "reverse_list_output_invariant", "field": field, "source_test": row["id"],
                                    "followup_test": follow, "reference_observation": observed,
                                    "authority": "unreviewed_candidate", "student_verdict_allowed": False}
                        relations.append(relation)
                        record["outcomes"].append({**relation, "outcome": outcome})
                    else:
                        generated = list(_model_candidates(planning_package, proposal, rng))
                        for case, level, case_seed in generated:
                            outcome = add(case, action_origin, level, proposal["tool"], case_seed, proposal["target"])
                            record["outcomes"].append(outcome)
                        # Resample only stochastic tools the model actually
                        # selected. Never silently replace a targeted case
                        # or create more worker executions for duplicates.
                        if (policy=="model" and proposal["tool"] in ("boundary","hypothesis","pattern")
                            and record["outcomes"] and all(x=="duplicate" for x in record["outcomes"])):
                            record["dedup_resamples"]=0
                            for _ in range(3):
                                session.check()
                                record["dedup_resamples"]+=1
                                for case,level,case_seed in _model_candidates(planning_package,proposal,rng):
                                    if sha(_canonical(manifest,case)) in seen:continue
                                    outcome=add(case,action_origin,level,proposal["tool"],case_seed,proposal["target"])
                                    record["outcomes"].append(outcome)
                                    if outcome=="accepted":record["dedup_recovered"]=True
                                    break
                                if record.get("dedup_recovered") or record["outcomes"][-1] in ("case_budget_deferred","matrix_capacity_deferred"):break
                    if policy != "fixed":
                        model_successes += 1
                    record["status"] = "executed"
                except (ProviderError, ValueError, TypeError, KeyError, SyntaxError, RecursionError) as exc:
                    model_errors += 1
                    record.update(status="rejected_or_unavailable", detail=(str(exc) or type(exc).__name__)[:120])
                    # Avoid repeatedly calling a demonstrably unavailable provider.
                    if isinstance(exc, ProviderError) and str(exc) in ("local_model_unavailable", "model_busy", "inference_deadline", "inference_cancelled"):
                        session.check()
                        stop = str(exc)
                        break
                finally:
                    record.update(elapsed_ms=round((time.monotonic() - started) * 1000, 3),
                                  new_tests=len(rows) - record["before_tests"],
                                  new_kills=sum(m["status"] == "KILLED_WRONG_ANSWER" for m in candidates) - record["before_killed"])
                    save_checkpoint()
                if adaptive_search_saturated(policy=policy, mandatory_complete=mandatory<=seen,
                        coverage=quality.coverage(manifest,rows), mutants=candidates, decisions=decisions,
                        has_additional_tests=any(not r["mandatory"] for r in rows)):
                    record["adaptive_stop"]="coverage_and_mutation_saturation"
                    save_checkpoint()
                    break
        # Fill unused mutation slots with distinct AST edits, but only when
        # there is room to verify them and finish the enlarged matrix.
        if limits.matrix_calls and mutation_feedback and policy=="model" and model_successes:
            phase="quality_refinement"
            known={m["id"] for m in candidates}
            for mutant in mutation_candidates(reference,limits.mutants*3):
                if len(candidates)>=limits.mutants:break
                if mutant["id"] in known:continue
                unknown=select_suite(rows,candidates,matrix,relations,LEVELS,manifest=manifest)["unknown_pairs"]
                if 2*(unknown+len(rows))>min(limits.worker_calls-len(session.calls),limits.matrix_calls-matrix_extra_calls):break
                candidates.append(mutant);known.add(mutant["id"])
                for row in rows:
                    probe(row,mutant)
                    if mutant["status"]!="UNRESOLVED":break
                save_checkpoint()
    except StopPreparation as exc:
        stop = str(exc)

    if stop == "planned_steps_finished" and (model_successes or policy == "fixed") and limits.matrix_calls:
        try:
            complete_matrix()
        except StopPreparation as exc:
            stop=str(exc)
    if stop == "planned_steps_finished" and not model_successes and policy != "fixed":
        stop = "model_no_valid_actions"
    if engine_revision() != session.revision:
        stop = "environment_changed"
    return snapshot(stop, finished=True)


def validate_artifact(package, artifact, image, *, allow_partial=False, allow_legacy_replay=False):
    """Strict by default. Legacy suites may only replay after current-oracle revalidation."""
    return _validate_artifact_core(package,artifact,image,allow_partial=allow_partial,allow_legacy_replay=allow_legacy_replay)

def _validate_artifact_core(package,artifact,image,*,allow_partial=False,allow_legacy_replay=False):
    image_id=_image_id(image)
    legacy=artifact.get("engine_revision")!=engine_revision()
    if artifact.get("image_id")!=image_id:
        raise ValueError("Prepared artifact environment changed")
    if legacy:
        if allow_partial or not allow_legacy_replay:
            raise ValueError("Prepared artifact environment changed")
        from .v4_preparation_compatibility import require_certificate
        require_certificate(package,artifact,image_id)
    return _validate_saved_artifact(package,artifact,allow_partial=allow_partial,legacy=legacy)


def _validate_saved_artifact(package, artifact, *, allow_partial=False, legacy=False):
    """Structural verification only. Environment authority is checked by the caller."""
    validate_package(package)
    domain=package["manifest"]
    if "development_only" in artifact:raise ValueError("Private artifact cannot enter public replay")
    if artifact.get("version") != VERSION or artifact.get("package_sha256") != digest(package):
        raise ValueError("Prepared artifact does not match package")
    if artifact.get("policy", "model") not in PREPARATION_POLICIES:
        raise ValueError("Unknown prepared artifact policy")
    if not allow_partial and (artifact.get("status") != "completed" or artifact.get("quality", {}).get("mandatory_complete") is not True):
        raise ValueError("Partial preparation cannot be replayed as a completed suite")
    rows = artifact["tests"]
    seen = set()
    if (not rows and not allow_partial) or len(rows) > 500:
        raise ValueError("Invalid saved suite size")
    for row in rows:
        stdin = _canonical(domain, row["case"])
        if stdin != row["stdin"] or sha(stdin) != row["id"] or row["id"] in seen:
            raise ValueError("Invalid saved test identity")
        if row.get("reference_repetitions") != 2 or judge_output(package, row["case"], row["expected"], row["expected"])["status"] != "accepted":
            raise ValueError("Invalid saved oracle observation")
        expected_properties = property_observations(package, row["case"], row["expected"])
        if row.get("reviewed_properties") != expected_properties or any(x["status"] != "satisfied" for x in expected_properties):
            raise ValueError("Saved reviewed property conflict")
        seen.add(row["id"])
    q=artifact.get("quality",{})
    modern="coverage_levels" in q
    # Recompute with the extent rule the artifact was prepared under; artifacts
    # without the field predate versioning and used rule 1.
    definition=q.get("coverage_definition",1) if modern else quality.COVERAGE_DEFINITION
    if definition not in (1,quality.COVERAGE_DEFINITION) or (not legacy and definition!=quality.COVERAGE_DEFINITION):
        raise ValueError("Saved coverage uses an unknown extent rule")
    if not legacy or modern:
        covered=quality.coverage(domain,rows,definition)
        if q.get("coverage_levels")!=covered or q.get("missing_generated_levels")!=[x for x in GENERATED_LEVELS if not covered[x]]:
            raise ValueError("Saved coverage differs from actual input extents")
        if q.get("finite_body_coverage")!=quality.finite_coverage(domain,rows):
            raise ValueError("Saved finite body coverage differs from observed inputs")
    mandatory = {sha(_canonical(domain, c["case"])) for c in [*package["controls"], *package["test_plan"].get("fixed", [])]}
    for c in package["controls"]:
        key = sha(_canonical(domain, c["case"]))
        row = next((r for r in rows if r["id"] == key), None)
        if row is None and allow_partial:
            continue
        if row is None or judge_output(package, c["case"], row["expected"], c["expected"])["status"] != "accepted":
            raise ValueError("Saved control disagrees")
    required = mandatory & seen if allow_partial else mandatory
    if artifact["extended"] != [r["id"] for r in rows] or not required <= set(artifact["core"]) <= seen or len(set(artifact["core"])) != len(artifact["core"]):
        raise ValueError("Invalid saved suite membership")
    by_relation_test={row["id"]:row for row in rows}
    for relation in artifact.get("relations", []):
        if (relation["source_test"] not in seen or relation["followup_test"] not in seen
                or relation.get("student_verdict_allowed") is not False):
            raise ValueError("Invalid relation observation")
        if relation.get("authority") == "owner_reviewed_logic_contract":
            rule = next((rule for rule in package.get("logic_contract", {}).get("relations", [])
                         if rule["id"] == relation.get("rule_id")), None)
            base_row = next(r for r in rows if r["id"] == relation["source_test"])
            follow_row = next(r for r in rows if r["id"] == relation["followup_test"])
            if rule is None or transform(rule, base_row["case"]) != follow_row["case"] or relation_observation(package, rule, base_row, follow_row) != relation or relation["reference_observation"] != "accepted":
                raise ValueError("Invalid reviewed relation evidence")
        elif relation.get("authority") != "unreviewed_candidate":
            raise ValueError("Unknown relation authority")
        elif relation.get("kind") in quality.AGGREGATE_RELATIONS:
            try:
                predicted=quality.verified_relation_prediction(relation,by_relation_test)
                target=by_relation_test[relation["followup_test"]]
                observed=judge_output(package,target["case"],target["expected"],predicted)["status"]
            except (ValueError,KeyError,TypeError,OverflowError) as exc:
                raise ValueError("Invalid aggregate relation evidence") from exc
            if observed!=relation["reference_observation"]:
                raise ValueError("Aggregate relation observation differs from saved outputs")
    by_test = {row["id"]: row for row in rows}
    mutant_ids = {m["id"] for m in artifact["mutants"]}
    if len(mutant_ids) != len(artifact["mutants"]):
        raise ValueError("Duplicate mutant identity")
    for obs in artifact["observations"]:
        if obs["test_id"] not in by_test or obs["mutant_id"] not in mutant_ids:
            raise ValueError("Invalid matrix observation identity")
        if obs["outcome"] == "wrong_answer" and obs.get("reproduced") is True:
            row = by_test[obs["test_id"]]
            if judge_output(package, row["case"], obs.get("actual"), row["expected"])["status"] != "rejected":
                raise ValueError("Confirmed mutation output does not disagree")
    selection = select_suite(rows, artifact["mutants"], artifact["observations"], artifact.get("relations", []), LEVELS, manifest=domain if modern or not legacy else None, coverage_definition=definition)
    if artifact.get("suite_selection") != selection or artifact["core"] != selection["core"] or artifact["extended"] != selection["extended"]:
        raise ValueError("Saved suite selection differs from verified observations")
    for mutant in artifact["mutants"]:
        if mutant["id"] != sha(mutant["source"]):
            raise ValueError("Mutation identity mismatch")
        if mutant["status"] == "KILLED_WRONG_ANSWER":
            if mutant["witness"] not in artifact["extended"] or not any(
                o["test_id"] == mutant["witness"] and o["mutant_id"] == mutant["id"]
                and o["outcome"] == "wrong_answer" and o.get("reproduced") is True
                for o in artifact["observations"]):
                raise ValueError("Missing confirmed mutation evidence")
    return artifact


class PreparationStore:
    """Private content-addressed local store. Hashes detect changes, not authenticity."""
    def __init__(self, root):
        self.root = Path(root)

    def save(self, artifact):
        key = digest(artifact)
        self.root.mkdir(parents=True, exist_ok=True)
        destination = self.root / (key + ".json")
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.root, delete=False) as file:
            temporary = Path(file.name)
            try:
                json.dump(artifact, file, ensure_ascii=True, allow_nan=False)
                file.close()
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
        return key

    def load(self, key):
        if type(key) is not str or not re.fullmatch(r"[a-f0-9]{64}", key):
            raise ValueError("Invalid preparation key")
        artifact = json.loads((self.root / (key + ".json")).read_text(encoding="utf-8"))
        if digest(artifact) != key:
            raise ValueError("Preparation hash mismatch")
        return artifact


def replay(package, artifact, source, *, suite="core", limits=PreparationLimits(),
           run=execute_stdio, image=None, cancel=None):
    """Run saved materialized tests on a new source, without invoking the reference."""
    return _replay_core(package,artifact,source,suite=suite,limits=limits,run=run,image=image,cancel=cancel)

def _replay_core(package,artifact,source,*,suite,limits,run,image,cancel):
    session = Session(limits, image, run, cancel)
    _validate_artifact_core(package,artifact,session.image,allow_legacy_replay=True)
    if suite not in ("core", "extended"):
        raise ValueError("Unknown suite")
    if type(source) is not str or not 0 < len(source.encode("utf-8")) <= MAX_SOURCE:
        raise ValueError("Invalid student source")
    by_id = {row["id"]: row for row in artifact["tests"]}
    core = artifact["core"]
    core_ids = set(core)
    selected = core if suite == "core" else core + [key for key in artifact["extended"] if key not in core_ids]
    results = []
    first_verified_ms = None
    first_verified_worker_calls = None
    stop = "suite_finished"
    try:
        for key in selected:
            row = by_id[key]
            actual = session.execute(source, row["stdin"])
            status = actual.get("status")
            if status == "ok":
                status = {"accepted": "match", "rejected": "wrong_answer",
                          "unavailable": "inconclusive"}[judge_output(package, row["case"], actual.get("stdout"), row["expected"])["status"]]
            if status == "match" and any(x["status"] == "violated" for x in property_observations(package, row["case"], actual.get("stdout"))):
                status = "inconclusive"
            if status == "wrong_answer":
                repeated = session.execute(source, row["stdin"])
                if repeated.get("status") != "ok" or repeated.get("stdout") != actual.get("stdout"):
                    status = "unstable"
                elif first_verified_ms is None:
                    first_verified_ms = round((time.monotonic() - session.started) * 1000, 3)
                    first_verified_worker_calls = len(session.calls)
            results.append({"test_id": row["id"], "outcome": status})
    except StopPreparation as exc:
        stop = str(exc)
    outcomes = [r["outcome"] for r in results]
    status = ("observed_mismatch" if "wrong_answer" in outcomes else
              "passed_selected_suite" if stop == "suite_finished" and len(results) == len(selected) and all(x == "match" for x in outcomes)
              else "inconclusive")
    return {"status": status, "stop_reason": stop, "scope": SCOPE, "suite": suite,
            "planned": len(selected), "executed": len(results), "results": results,
            "first_verified_ms": first_verified_ms, "first_verified_worker_calls": first_verified_worker_calls,
            "artifact_sha256": digest(artifact), "source_sha256": sha(source), "workers": session.calls}
