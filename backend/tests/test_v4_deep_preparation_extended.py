import ast
import json
import sys
from pathlib import Path

import pytest

from algoxray.v4_contracts import validate_package, serialize, parse_stdin
from algoxray.v4_preparation import mutation_candidates
from algoxray.v4_preparation_symbolic import proposals as smt, supports
from algoxray.v4_preparation_structured import proposals as structural

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"benchmarks/mvp_research"))
from deep_development_cases import cases

def test_original_corpus_has_six_distinct_valid_groups():
    data=cases()
    assert len(data)==len({x["family"] for x in data})==6
    for task in data:
        p=validate_package(task["package"])
        assert task["split"]=="development_only" and task["training_approved"] is False
        assert len(task["programs"])==3
        for source in [p["reference"],p["reference_alt"],*(r["source"] for r in task["programs"])]:
            ast.parse(source)
        assert len({p["reference"],p["reference_alt"],*(r["source"] for r in task["programs"])})==5
        for row in task["programs"]:
            if row["label"]=="defective":
                assert parse_stdin(p["manifest"],serialize(p["manifest"],row["witness"]))==row["witness"]

def test_symbolic_multiscalar_relation_and_mutant_difference():
    pytest.importorskip("z3")
    p=cases()[0]["package"]
    assert supports(p)
    target=p["reference"].replace("a<=d and c<=b","a<d and c<b")
    seen=[{"a":-1,"b":0,"c":0,"d":2}]
    rows=smt(p,seen,target_source=target)
    assert rows and len(rows)<=6
    assert any(r["kind"]=="mutant_predicate_difference" for r in rows)
    for row in rows:
        c=row["case"]
        assert c not in seen and c["a"]<=c["b"] and c["c"]<=c["d"]
        assert parse_stdin(p["manifest"],serialize(p["manifest"],c))==c
        if row["kind"]=="mutant_predicate_difference":
            # A nested predicate may differ even when the whole condition is
            # masked; don't claim whole-program inequivalence from SMT alone.
            assert c["a"]==c["d"] or c["c"]==c["b"]

def test_structural_proposals_are_deterministic_legal_and_nontrivial():
    for task in cases()[1:]:
        p=task["package"]
        rows=structural(p,2026)
        assert rows==structural(p,2026)
        assert rows
        assert len({serialize(p["manifest"],r["case"]) for r in rows})==len(rows)
        for row in rows:
            assert parse_stdin(p["manifest"],serialize(p["manifest"],row["case"]))==row["case"]
    graph=cases()[3]["package"]
    assert {"directed_chain","directed_cycle","disconnected_components"}<={r["kind"] for r in structural(graph,2026)}

def test_mutation_family_diversity():
    p=cases()[2]["package"]
    mutants=mutation_candidates(p["reference"],12)
    assert len(mutants)==12
    assert {"comparison","loop_bound","index","arithmetic","aggregation"}<={m["family"] for m in mutants}
    assert all(m["status"]=="UNRESOLVED" and m["witness"] is None for m in mutants)
    assert len({m["id"] for m in mutants})==12

def test_new_development_corpus_excluded_from_heldout():
    from run_catalog_evaluation import development_identities, program_identity
    families, sources, ids = development_identities()
    for task in cases():
        p = task["package"]
        assert task["family"] in families
        assert p["manifest"]["id"] in ids
        assert program_identity(p["reference"]) in sources
        assert program_identity(p["reference_alt"]) in sources
        assert all(program_identity(row["source"]) in sources for row in task["programs"])

@pytest.mark.parametrize("task_index,tool",[(0,"symbolic_predicate"),(3,"structured_cases")])
def test_model_can_select_extended_tools(task_index,tool):
    if tool=="symbolic_predicate":
        pytest.importorskip("z3")
    from algoxray.v4_preparation import prepare, PreparationLimits
    from algoxray.v4_run_report import sha
    p=cases()[task_index]["package"]
    image="sha256:"+"a"*64
    class Model:
        model="test-double"
        def propose(self,task,data,schema):
            assert task=="preparation_plan"
            assert tool in data["allowed_tools"]
            return {"tool":tool,"target":"general","reason":"directed structural test"}
    def worker(source,stdin,**kwargs):
        case=parse_stdin(p["manifest"],stdin)
        if task_index==0:
            expected=max(0,min(case["b"],case["d"])-max(case["a"],case["c"])+1)
        else:
            n,a=case["n"],case["a"]
            dist=[-1]*n
            dist[0]=0
            queue=[0]
            for u in queue:
                for v in range(n):
                    if a[u][v] and dist[v]==-1:
                        dist[v]=dist[u]+1
                        queue.append(v)
            expected=dist[-1]
        if source not in (p["reference"],p["reference_alt"]):
            expected+=1
        return {"status":"ok","stdout":str(expected),"image_id":image,"cleanup_confirmed":True,
                "source_sha256":sha(source),"input_sha256":sha(stdin)}
    artifact=prepare(p,provider=Model(),run=worker,image=image,
                     limits=PreparationLimits(wall_seconds=60,worker_calls=180,cases=40,mutants=4,model_steps=1))
    assert artifact["status"]=="completed",artifact["stop_reason"]
    assert artifact["decisions"][0]["status"]=="executed"
    assert artifact["decisions"][0]["new_tests"]>0
    assert any(r["strategy"]==tool for r in artifact["tests"])

def test_structural_code_identity_ignores_whitespace_and_comments():
    from run_catalog_evaluation import program_identity
    assert program_identity("x = 1\nprint(x)\n") == program_identity("# comment\nx=1\nprint( x )")
    assert program_identity("x=1\nprint(x)") != program_identity("x=2\nprint(x)")

def test_dataset_audit_rejects_changed_fingerprint(tmp_path):
    from algoxray.v4_contracts import digest
    sys.path.insert(0,str(ROOT/"tools"))
    from audit_v4_development_dataset import rows
    path=tmp_path/"records.jsonl"
    row={"split":"development_only","training_approved":False}
    path.write_text(json.dumps({"record_id":digest(row),**row})+"\n",encoding="utf-8")
    assert len(list(rows(path)))==1
    path.write_text(json.dumps({"record_id":digest(row),**row,"training_approved":True})+"\n",encoding="utf-8")
    with pytest.raises(ValueError,match="fingerprint"):
        list(rows(path))

def test_structured_repeated_bodies_mix_boundaries():
    from copy import deepcopy
    p=deepcopy(cases()[0]["package"])
    p["manifest"]["repeat"]={"min":1,"max":4}
    p["controls"]=[{"case":{"t":1,"cases":[row["case"]]},"expected":row["expected"],"origin":row["origin"]} for row in p["controls"]]
    rows=structural(p,2026)
    assert rows and all(row["kind"]=="mixed_repeated_cases" for row in rows)
    for row in rows:
        case=row["case"]
        assert case["t"]>=2 and case["cases"][0]!=case["cases"][1]
        assert parse_stdin(p["manifest"],serialize(p["manifest"],case))==case

def test_competing_graph_routes_are_prepared_even_if_model_chooses_hypothesis():
    from algoxray.v4_preparation import prepare, PreparationLimits
    from algoxray.v4_preparation_structured import competing_graph_cases
    from algoxray.v4_run_report import sha
    task=cases()[3];p=task["package"]
    candidates=competing_graph_cases(p,2026)
    assert len(candidates)==2
    known=next(x["witness"] for x in task["programs"] if x["id"]=="lifo_instead_of_fifo")
    assert all(x["case"]!=known for x in candidates)
    image="sha256:"+"a"*64
    def distance(case,lifo=False):
        n,a=case["n"],case["a"];d=[-1]*n;d[0]=0;q=[0]
        while q:
            u=q.pop() if lifo else q.pop(0)
            for v in range(n):
                if a[u][v] and d[v]==-1:
                    d[v]=d[u]+1;q.append(v)
        return d[-1]
    assert any(distance(x["case"])!=distance(x["case"],True) for x in candidates)
    class Model:
        model="test-double"
        def propose(self,task,data,schema):
            return {"tool":"hypothesis","target":"general","reason":"grammar tests"}
    def worker(source,stdin,**kwargs):
        case=parse_stdin(p["manifest"],stdin)
        output=distance(case)
        if source not in (p["reference"],p["reference_alt"]):output+=1
        return {"status":"ok","stdout":str(output),"image_id":image,"cleanup_confirmed":True,
                "source_sha256":sha(source),"input_sha256":sha(stdin)}
    artifact=prepare(p,provider=Model(),run=worker,image=image,
                     limits=PreparationLimits(wall_seconds=60,worker_calls=180,cases=40,mutants=4,model_steps=1))
    assert artifact["status"]=="completed"
    assert any(row["strategy"]=="competing_graph_routes" for row in artifact["tests"])
