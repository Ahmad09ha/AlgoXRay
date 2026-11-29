"""Shared preparation consumers accept internal typed domains, not new public packages."""
import copy,itertools,json
import pytest
from algoxray.v4_domain_grammar import GrammarPlan
from algoxray.v4_contracts import (validate_manifest,validate_package,validate_case,serialize,parse_stdin,generate,complexity,smaller)
from algoxray.v4_test_plan import plan,construct,unique_proposals
from algoxray.v4_guidance import hypothesis_cases,case_schema,suggestions
from algoxray.v4_provider import MockProvider
from algoxray.v4_preparation_quality import coverage,finite_coverage,finite_cases,relation_proposals
from algoxray.v4_preparation_structured import proposals,supported,word_boundary_cases,competing_graph_cases

def int_field(name,lo,hi,**kw):return {"name":name,"ranges":[[lo,hi]],**kw}
def line(*fields):return {"line":list(fields)}
def repeat(name,count,*body):return {"repeat":{"name":name,"count":{"ref":count},"body":list(body)}}
def native(*steps):return GrammarPlan.compile({"steps":list(steps)})
def package(m,controls=()):
    return {"manifest":m,"controls":list(controls),"test_plan":{"version":1,"patterns":{}}}

def test_shared_generation_quality_and_shrinking():
    m=native(line(int_field("n",1,4)),line(int_field("a",1,3,length={"ref":"n"},sum_max=5)),
             line(int_field("m",1,3)),line(int_field("q",1,5,length={"ref":"m"},upper={"sum":"a"})))
    spec=m.describe()
    assert GrammarPlan.compile(spec).describe()==spec
    c=construct(m,9,"maximum");assert c["n"]==4 and sum(c["a"])==5
    assert validate_case(m,c) is c
    assert parse_stdin(m,serialize(m,c))==c
    # Drive the actual existing planner and canonical deduplication.
    pkg=package(m,[{"case":construct(m,0,"minimum"),"origin":"published"}])
    generated=list(plan(pkg,2026,10))
    structured=proposals(pkg,2026,max_cases=6);assert structured
    generated.extend({"case":r["case"],"level":"varied"} for r in structured)
    generated.extend({"case":c,"level":"varied"} for c in hypothesis_cases(m,9,7))
    generated.extend([{"case":generated[0]["case"],"level":"middle"},{"case":{**c,"q":[6]*c["m"]},"level":"varied"}])
    stats={"proposed":0,"rejected_invalid":0,"duplicate":0}
    accepted=list(unique_proposals(m,generated,stats))
    assert stats["rejected_invalid"]==1 and stats["duplicate"]>=1
    assert len(accepted)+stats["rejected_invalid"]+stats["duplicate"]==stats["proposed"]
    assert len({key for _,key in accepted})==len(accepted)
    rows=[r for r,_ in accepted]
    levels=coverage(m,rows);assert all(levels[k]>0 for k in ("published","minimum","maximum","varied"))
    for row in rows:
        case=row["case"];assert sum(case["a"])<=5 and len(case["a"])==case["n"]
        assert max(case["q"])<=sum(case["a"]) and len(case["q"])==case["m"]
    assert not finite_coverage(m,rows)["applicable"]
    assert all(parse_stdin(m,serialize(m,x))==x for x in generate(m,1,7))
    reduced=list(smaller(m,c));assert reduced
    assert all(complexity(m,x)<complexity(m,c) and parse_stdin(m,serialize(m,x))==x for x in reduced)
    assert supported(pkg) and word_boundary_cases(pkg,1)==[] and competing_graph_cases(pkg,1)==[]
    assert list(relation_proposals(m,rows,[]))==[]
    with pytest.raises(ValueError):construct(m,1,"varied",{"a":["ascending"]})

def test_exact_small_native_finite_coverage():
    m=native(line(int_field("n",1,2)),repeat("rows","n",line({"name":"x","ranges":[[-1,-1],[1,1]]})))
    expected=[{"n":n,"rows":[{"x":x} for x in row]} for n in (1,2) for row in itertools.product((-1,1),repeat=n)]
    all_cases=m.finite_cases();assert all_cases==expected and len(all_cases)==6
    rows=[{"case":expected[0],"level":"minimum"}]
    info=finite_coverage(m,rows);assert info["applicable"] and info["covered"]==1 and info["possible"]==6
    assert list(finite_cases(m,rows))==expected[1:]
    assert finite_coverage(m,rows+[{"case":x,"level":"varied"} for x in finite_cases(m,rows)])["covered"]==6
    assert m.finite_cases(5) is None
    assert native(line(int_field("n",1,100000)),line(int_field("a",1,1,length={"ref":"n"}))).finite_cases() is None

def test_native_model_schema_rejection_and_no_public_admission():
    m=native(line(int_field("n",1,3)),line({"name":"a","ranges":[[-1,-1],[1,2]],"length":{"ref":"n"}}),
             line(int_field("q",1,2)),repeat("queries","q",line(int_field("v",1,2))))
    schema=case_schema(m);p=schema["properties"]
    assert p["a"]["minItems"]==1 and p["a"]["maxItems"]==3
    assert p["a"]["items"]["anyOf"]==[{"type":"integer","minimum":-1,"maximum":-1},{"type":"integer","minimum":1,"maximum":2}]
    assert p["queries"]["maxItems"]==2 and p["queries"]["items"]["additionalProperties"] is False
    good={"n":2,"a":[-1,1],"q":1,"queries":[{"v":2}]}
    def proposal(c):return {"case":c,"prediction":"mismatch","hypothesis_index":-1}
    result={"proposals":[proposal(good),proposal({**good,"a":[0,1]}),proposal({**good,"q":2})]}
    class Provider:
        def propose(self,task,data,schema,**kwargs):
            assert task=="case_suggestions"
            assert data["manifest"]=={"native_grammar":m.describe()}
            json.dumps(data)
            return result
    valid,rejected=suggestions(Provider(),m,"print(0)")
    assert len(valid)==1 and valid[0]["case"]==good and rejected==2
    # An in-memory native plan is intentionally not a new public schema.
    for public in (m,{"schema_version":3,"grammar":m.describe()}):
        with pytest.raises(ValueError):validate_manifest(public)
        with pytest.raises(ValueError):validate_package({"manifest":public,"reference":"print(0)","controls":[]})

def test_native_boundary_matches_without_constructing_max(monkeypatch):
    m=native(line(int_field("n",1,100000)),line(int_field("a",1,3,length={"ref":"n"},sum_max=100000)))
    small=m.construct(1,"minimum")
    big=m.construct(1,"maximum")
    assert m.extent_matches(big,"maximum")
    monkeypatch.setattr(GrammarPlan,"construct",lambda *args:pytest.fail("coverage allocated a generated case"))
    assert m.extent_matches(small,"minimum") and not m.extent_matches(small,"maximum")
    assert m.extent_matches(big,"maximum") and not m.extent_matches(big,"minimum")


def test_actual_preparation_tool_dispatch_and_bounded_summary():
    import random
    from algoxray.v4_preparation import _model_candidates,_case_summary
    from algoxray.v4_run_report import sha
    m=native(line(int_field("n",1,3)),repeat("rows","n",line(int_field("m",1,3)),
        repeat("items","m",line(int_field("x",0,2)))))
    pkg=package(m);c=construct(m,2,"maximum")
    for decision in ({"tool":"targeted_case","case":c},{"tool":"boundary","level":"maximum"},{"tool":"hypothesis"}):
        rows=list(_model_candidates(pkg,decision,random.Random(7)));assert rows
        for case,level,seed in rows:assert parse_stdin(m,serialize(m,case))==case
    with pytest.raises(ValueError):list(_model_candidates(pkg,{"tool":"targeted_case","case":{**c,"n":1}},random.Random(7)))
    for tool in ("literal_boundaries","pattern"):
        with pytest.raises(ValueError,match="native projection"):list(_model_candidates(pkg,{"tool":tool},random.Random(7)))
    # A nested, branching case is bounded globally rather than multiplying
    # a fixed prefix per branch. The original case remains unchanged.
    def large(level):
        if level==0:return {f"value_{i}":123456789012345 for i in range(16)}
        return {"count":3,"children":[large(level-1) for _ in range(3)]}
    c=large(4);before=copy.deepcopy(c);raw="1 "*1000
    summary=_case_summary({"case":c,"stdin":raw,"level":"maximum","id":sha(raw)})
    assert "case" not in summary and len(json.dumps(summary).encode())<=4400
    assert summary["input_sha256"]==sha(raw) and c==before
    tiny={"a":[1,2]}
    assert _case_summary({"case":tiny,"stdin":"1 2\n","level":"minimum","id":"tiny"})=={"case":tiny,"level":"minimum"}
