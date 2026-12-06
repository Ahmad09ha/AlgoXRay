import copy
import pytest
from algoxray.problem_engine_v3 import (compile_ir,understand,extract_samples,quoted_samples,
    CompileError,to_ir,REVISION)
import hashlib, json
from pathlib import Path

_LEGACY = json.loads((Path(__file__).parent / "data" / "legacy_template_irs.json").read_text(encoding="utf-8"))

def legacy_ir(statement):
    """R6: the IR the removed source templates produced for this statement, recorded once
    from the last template code, so these generator tests keep their exact domains."""
    ir = _LEGACY.get(hashlib.sha256(statement.encode("utf-8")).hexdigest())
    return copy.deepcopy(ir)
from algoxray.v4_intake import prepare_problem
from algoxray.v4_contracts import parse_stdin,serialize
from algoxray.v4_provider import ProviderError

def integer(name="n",lo=1,hi=9):return {"name":name,"kind":"int","min":lo,"max":hi}
def word(name="s",lo=1,hi=8):return {"name":name,"kind":"word","min":lo,"max":hi,"alphabet":"abc"}
def ints(name="a",**kwargs):return {"name":name,"kind":"ints","min":0,"max":9,**kwargs}
def matrix(**kwargs):return {"name":"a","kind":"matrix","min":0,"max":9,**kwargs}
def make_ir(rows,repeat=None,relations=None,output=None,unresolved=None):
    ir={"rows":rows,"output":output or {"policy":"tokens"},"evidence":[],"unresolved":unresolved or []}
    if repeat is not None:ir["repeat"]=repeat
    if relations is not None:ir["relations"]=relations
    return ir
def rep(lo=1,hi=10):return {"min":lo,"max":hi,"quote":f"{lo} <= t <= {hi}"}
# Synthetic development matrix. Separate from any future independently held-out set.
VALID=[
 ("scalar",make_ir([[integer()]]),"4"),
 ("negative_scalar",make_ir([[integer(lo=-9,hi=-1)]]),"-4"),
 ("zero_scalar",make_ir([[integer(lo=0,hi=0)]]),"0"),
 ("two_scalars",make_ir([[integer("n"),integer("m")]]),"1 2"),
 ("separate_scalars",make_ir([[integer("n")],[integer("m")]]),"1\n2"),
 ("word",make_ir([[word()]]),"abc"),
 ("punctuation",make_ir([[{**word(lo=3,hi=3),"alphabet":"+-X"}]]),"++X"),
 ("choices",make_ir([[{"name":"s","kind":"word","min":2,"max":4,"choices":["GO","STOP","WAIT"]}]]),"STOP"),
 ("fixed_list",make_ir([[ints(length=3)]]),"0 1 2"),
 ("dependent_list",make_ir([[integer()],[ints(length_from="n")]]),"3\n0 1 2"),
 ("unique_list",make_ir([[ints(length=3,unique=True)]]),"0 1 2"),
 ("sorted_list",make_ir([[ints(length=3,sorted=True)]]),"0 1 1"),
 ("fixed_matrix",make_ir([[matrix(rows=2,cols=3)]]),"1 2 3\n0 1 2"),
 ("dependent_matrix",make_ir([[integer("n",1,4),integer("m",1,4)],[matrix(rows_from="n",cols_from="m")]]),"2 2\n0 1\n2 3"),
 ("repeat_scalar",make_ir([[integer()]],rep()),"2\n1\n2"),
 ("repeat_binary",make_ir([[integer("a",0,1),integer("b",0,1),integer("c",0,1)]],rep(1,1000)),"2\n1 1 1\n0 0 0"),
 ("repeat_words",make_ir([[word()]],rep()),"2\nabc\nb"),
 ("repeat_list",make_ir([[integer()],[ints(length_from="n")]],rep(1,4)),"2\n2\n1 2\n1\n9"),
 ("float_output",make_ir([[integer()]],output={"policy":"float_tokens","tolerance":{"abs":0.001,"rel":0.001}}),"1"),
 ("relation",make_ir([[integer("a",1,3),integer("b",4,9)]],relations=[{"left":"a","right":"b","op":"lt"}]),"2 4"),
]
@pytest.mark.parametrize("name,ir,stdin",VALID,ids=[x[0] for x in VALID])
def test_supported_development_families(name,ir,stdin):
    # No evidence invented: the draft can compile but remains unapproved.
    statement="Synthetic fixture "+name+"\n"+ir.get("repeat",{}).get("quote","")
    intake=prepare_problem("text",text=statement,samples=[{"stdin":stdin,"stdout":"0"}])["intake"]
    d=compile_ir(statement,ir,intake)
    assert d["compiler"]["lowered_to"]==2
    assert d["compiler"]["approval_required"]
    assert not d["compiler"]["semantic_completeness_verified"]
    assert len(d["compiler"]["roundtrip_checks"])==5
    m=d["manifest"]
    assert parse_stdin(m,serialize(m,parse_stdin(m,stdin)))==parse_stdin(m,stdin)

INVALID=[
 ("nested", {**make_ir([[integer()]]),"nested_repeat":{"max":2}}, "unsupported_structure"),
 ("decimal", make_ir([[{"name":"x","kind":"decimal","min":0,"max":1}]]),"unsupported_structure"),
 ("graph", make_ir([[{"name":"g","kind":"graph","min":1,"max":20}]]),"unsupported_structure"),
 ("unknown_predicate", {**make_ir([[integer()]]),"predicate":"exec('print(1)')"},"unsupported_structure"),
 ("byte_over_budget",make_ir([[{**ints(length=150000),"max":10**15}]]),"execution_capacity_or_domain"),
 ("impossible_unique",make_ir([[{"name":"v","kind":"ints","min":0,"max":1,"length":3,"unique":True}]]),"invalid_contract"),
]
@pytest.mark.parametrize("name,ir,code",INVALID,ids=[x[0] for x in INVALID])
def test_unsupported_is_not_silently_approximated(name,ir,code):
    before=copy.deepcopy(ir)
    with pytest.raises(CompileError) as error:compile_ir("Synthetic "+name,ir)
    assert error.value.code==code
    assert ir==before

def test_repeat_over_the_case_limit_is_capped_explicitly_not_silently():
    # Owner policy 2026-11-29 replaced rejection with an explicit, reviewed cap:
    # the declared count is kept, the cap is recorded and reviewed, the IR is untouched.
    ir=make_ir([[integer()]],rep(1,10001));before=copy.deepcopy(ir)
    draft=compile_ir("Synthetic repeat_over_budget",ir)
    assert draft["manifest"]["repeat"]["declared_max"]==10001 and draft["manifest"]["repeat"]["max"]<=10000
    assert any("generation capped" in note for note in draft["compiler"]["canonicalization"])
    assert any("worker capacity" in x for x in draft["provenance"]["unresolved"])
    assert ir==before

def test_exact_sample_extraction_and_quote_only_fallback():
    s="Title\nInput\nA number.\nOutput\nPrint a number.\nExamples\nInput\n1\nOutput\n2\nInput\n3\nOutput\n4\nNote\nExplanation."
    assert extract_samples(s)==[{"stdin":"1","stdout":"2"},{"stdin":"3","stdout":"4"}]
    assert quoted_samples(s,["Input\n1\nOutput\n2"])==[{"stdin":"1","stdout":"2"}]
    with pytest.raises(CompileError):quoted_samples(s,["Input\n1\nOutput\n9"])
    with pytest.raises(CompileError):quoted_samples(s,["Input\n1\nOutput\n"])
    assert not extract_samples("Title\nInput\nA number.\nOutput\nPrint a number.")

def test_repeat_quote_and_semantic_gaps_block_approval():
    s="Input\nThe number t is given.\nOutput\nPrint the result."
    ir=make_ir([[integer()]],rep(),unresolved=["Sum of n across all cases"])
    out=compile_ir(s,ir)
    assert out["compiler"]["status"]=="needs_review"
    assert any("Unverified repeat" in x for x in out["provenance"]["unresolved"])
    assert "Sum of n across all cases" in out["provenance"]["unresolved"]

class Sequence:
    def __init__(self,items):self.items=list(items);self.calls=[]
    def propose(self,task,context,schema):
        self.calls.append((task,context))
        return self.items.pop(0)

def test_retry_uses_sample_feedback_and_no_fabricated_values():
    s="Input\nAn integer n (1 <= n <= 9).\nOutput\nPrint n.\nExamples\nInput\n3\nOutput\n3"
    good=make_ir([[integer()]])
    good["evidence"]=[{"field":"n","attribute":a,"quote":"1 <= n <= 9"} for a in ("min","max")]
    # A wrong structure cannot be corrected from the source: the retry needs the samples.
    bad=make_ir([[integer(),integer("k")]])
    provider=Sequence([bad,good])
    out=understand(s,None,provider,attempts=2)
    assert out["compiler"]["sample_origin"]=="source_labels"
    assert out["compiler"]["status"]=="draft_validated"
    assert len(out["compiler"]["history"])==2
    assert "sample_mismatch" in provider.calls[-1][1]["repair_feedback"][0]
    assert out["intake"]["samples"]==[{"stdin":"3","stdout":"3"}]

def test_a_value_contradicted_by_the_source_chain_is_corrected_without_a_retry():
    s="Input\nAn integer n (1 <= n <= 9).\nOutput\nPrint n.\nExamples\nInput\n3\nOutput\n3"
    provider=Sequence([make_ir([[integer(hi=2)]])])
    out=understand(s,None,provider,attempts=1)
    assert out["compiler"]["status"]=="draft_validated" and out["manifest"]["fields"][0]["max"]==9
    assert any("n.max 2 replaced by 9" in x for x in out["compiler"]["canonicalization"])

def test_api_preserves_author_guard_and_legacy_engine(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from algoxray import problem_engine_api
    from algoxray.v4_preparation import engine_revision
    revision=engine_revision()
    app=FastAPI();app.include_router(problem_engine_api.router_for_problem_engine(lambda request:None,"author"))
    c=TestClient(app)
    url="/api/v4/problem-engine"
    assert c.get(url+"/capabilities").status_code==404
    assert c.post(url+"/draft",json={"statement":"Input","schema_version":2}).status_code==403
    assert c.post(url+"/draft",headers={"X-AlgoXRay-Token":"author"},json={"statement":"Input","schema_version":1}).status_code==422
    monkeypatch.setattr(problem_engine_api,"provider_for",lambda *a,**k:Sequence([make_ir([[integer()]])]*4))
    r=c.post(url+"/draft",headers={"X-AlgoXRay-Token":"author"},json={"statement":"Read n.","schema_version":2})
    assert r.status_code==200,r.text
    assert r.json()["status"]=="draft_unreviewed"
    assert engine_revision()==revision


def test_model_quote_fallback_only_uses_complete_source_pair():
    statement=("A problem\nInput\nAn integer n (1 <= n <= 9).\nOutput\nPrint n.\n"
               "Examples\nThe following is a sample:\nInput\n3\nOutput\n3\nNote\nThis is an illustration.")
    good=make_ir([[integer()]])
    good["evidence"]=[{"field":"n","attribute":a,"quote":"1 <= n <= 9"} for a in ("min","max")]
    p=Sequence([{"quotes":["Input\n3\nOutput\n3"]},good])
    d=understand(statement,None,p,attempts=2)
    assert d["compiler"]["sample_origin"]=="model_located_source_quotes"
    assert d["intake"]["samples"]==[{"stdin":"3","stdout":"3"}]
    assert len(p.calls)==2
    assert all(task=="contract_draft" for task,_ in p.calls)
    assert [ctx["stage"] for _,ctx in p.calls]==["sample_quote_extraction","problem_understanding_v3"]
    p=Sequence([{"quotes":["Input\n3\nOutput\n5"]},good])
    d=understand(statement,None,p,attempts=2)
    assert d["compiler"]["sample_origin"]=="missing"
    assert not d["intake"]["samples"]
    assert d["compiler"]["history"][0]["status"]=="rejected"

def test_declared_large_list_is_not_clipped_to_worker_limit():
    ir=make_ir([[ints(length=150001)]])
    with pytest.raises(CompileError) as e:compile_ir("Read 150001 integers.",ir)
    assert e.value.code=="execution_capacity_or_domain"
    assert ir["rows"][0][0]["length"]==150001


ORDERED_SOURCE=("Input\nThe first line of the input contains two integers n and k "
                "(1\u2009\u2264\u2009k\u2009\u2264\u2009n\u2009\u2264\u200950) separated by a single space.\n"
                "The second line contains n space-separated integers a1, a2, ..., an (0 <= ai <= 100), "
                "where ai is the score earned by the participant who got the i-th place. "
                "The given sequence is non-increasing (that is, for all i from 1 to n - 1 the following condition is fulfilled: ai >= ai + 1).\n"
                "Output\nOutput the number of participants.\nExamples\nInput\n8 5\n10 9 8 7 7 7 5 5\nOutput\n6\nInput\n4 2\n0 0 0 0\nOutput\n0")

def test_ordered_list_source_compiler_model_reviews_and_preserves_relations():
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,validate_case,smaller
    from algoxray.v4_test_plan import construct
    from algoxray.v4_guidance import hypothesis_cases
    ir=legacy_ir(ORDERED_SOURCE)
    assert ir["relations"]==[{"left":"n","right":"k","op":"ge"}]
    assert ir["rows"][1][0]=={"name":"a","kind":"ints","min":0,"max":100,"length_from":"n","descending":True}
    d=compile_ir(ORDERED_SOURCE,ir,{"samples":extract_samples(ORDERED_SOURCE)})
    assert d["compiler"]["status"]=="draft_validated",d["compiler"]
    assert d["compiler"]["sample_count"]==2
    assert not d["constraint_review"]["uncited_attributes"]
    m=d["manifest"];validate_manifest(m)
    good=parse_stdin(m,"8 5\n10 9 8 7 7 7 5 5")
    for bad in ("2 3\n100 0","2 1\n0 100","2 1\n101 0","2 1\n1","0 1\n","51 1\n"+"0 "*51):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    for c in [*generate(m,2,12),*hypothesis_cases(m,3,10),*[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")],*smaller(m,good)]:
        validate_case(m,c)
        assert 1<=c["k"]<=c["n"]<=50 and len(c["a"])==c["n"]
        assert c["a"]==sorted(c["a"],reverse=True)
        assert parse_stdin(m,serialize(m,c))==c
    assert construct(m,1,"maximum")=={"n":50,"k":50,"a":[100]*50}
    assert construct(m,1,"minimum")=={"n":1,"k":1,"a":[0]}
    conflicting=copy.deepcopy(m);conflicting["fields"][2]["sorted"]=True
    with pytest.raises(ValueError,match="Conflicting"):validate_manifest(conflicting)

def test_imported_exponents_and_grouped_bounds_remain_exact():
    from algoxray.v4_authoring import parse_problem
    from algoxray.v4_draft_review import literal_numbers
    html='<div class="problem-statement"><div>Input</div><p>An integer from 1 to 10<sup>9</sup>.</p><div class="sample-test"><div class="input"><pre>2</pre></div><div class="output"><pre>4</pre></div></div></div>'
    d=parse_problem(html,"https://codeforces.com/problemset/problem/1/A")
    assert "10^(9)" in d["statement"] and d["samples"]==[{"stdin":"2","stdout":"4"}]
    assert literal_numbers("1 <= x <= 10^(9)")=={"1","1000000000"}
    assert literal_numbers("1 <= x <= 1\u2009000\u2009000")=={"1","1000000"}
    statement="Input\nThe input contains three positive integer numbers in the first line: n, m and a (1 <= n, m, a <= 10^(9)).\nOutput\nPrint the answer."
    ir=legacy_ir(statement)
    assert ir and [f["max"] for f in ir["rows"][0]]==[10**9]*3
    d=compile_ir(statement,ir)
    assert d["compiler"]["status"]=="draft_validated"


def dependent_word_statements():
    return [
        ("Input\nEach of the first two lines contains a bought string. The strings' lengths range from 1 to 100 inclusive. It is guaranteed that the strings are of the same length and also consist of uppercase and lowercase Latin letters.\nOutput\nPrint comparison.\nExamples\nInput\nab\naB\nOutput\n0",
         "first","second","ab\naB","a\nbb"),
        ("Input\nThe first line contains integer n (1 <= n <= 50) - the number of stones on the table.\nThe next line contains string s, which represents the colors of the stones. We'll consider the stones in the row numbered from 1 to n from left to right. Then the i-th character s equals \"R\", if the i-th stone is red, \"G\", if it's green and \"B\", if it's blue.\nOutput\nPrint the answer.\nExamples\nInput\n3\nRRG\nOutput\n1",
         "n","s","3\nRRG","3\nRG"),
    ]

def test_dependent_word_grammar_source_and_all_generation_paths():
    from algoxray.v4_contracts import parse_stdin,serialize,validate_manifest,validate_case,generate,smaller
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_test_plan import construct
    from algoxray.v4_preparation_structured import word_boundary_cases
    for statement,parent,name,good,bad in dependent_word_statements():
        ir=legacy_ir(statement);assert ir
        d=compile_ir(statement,legacy_ir(statement),{"samples":extract_samples(statement)})
        assert d["compiler"]["status"]=="draft_validated",d["compiler"]
        assert not d["constraint_review"]["uncited_attributes"]
        m=d["manifest"];validate_manifest(m)
        assert m["fields"][1]["length_from"]==parent
        example=parse_stdin(m,good)
        with pytest.raises(ValueError,match="Dependent word length"):parse_stdin(m,bad)
        cases=[*generate(m,2026,12),*hypothesis_cases(m,3,10),
            *[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")],*smaller(m,example)]
        pkg={"manifest":m,"reference":"s=input()\nprint(len(s)<10)\n"}
        cases.extend(p["case"] for p in word_boundary_cases(pkg,2026))
        for c in cases:
            validate_case(m,c)
            expected=len(c[parent]) if type(c[parent]) is str else c[parent]
            assert len(c[name])==expected
            assert parse_stdin(m,serialize(m,c))==c
        assert any(len(c[name])<len(example[name]) for c in smaller(m,example))
        assert any(len(c[name])==m["fields"][1]["max"] for c in cases)
        for update in ({"length_from":name},{"length_from":"unknown"},{"min":0}):
            wrong=copy.deepcopy(m);wrong["fields"][1].update(update)
            with pytest.raises(ValueError):validate_manifest(wrong)
    # Unknown source variants: see test_variants_and_dropped_constraints_are_not_validated_without_templates.


def test_structured_domains_roundtrip_generation_and_shrinking():
    from algoxray.v4_contracts import parse_stdin,serialize,validate_manifest,validate_case,generate,smaller
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_test_plan import construct
    from algoxray.v4_preparation_quality import extent_matches
    from algoxray.v4_preparation_structured import word_boundary_cases
    from algoxray.v4_spec_v2 import complexity
    matrix=("Input\nThe input consists of five lines, each line contains five integers: the j-th integer in the i-th line of the input represents the element of the matrix that is located on the intersection of the i-th row and the j-th column. It is guaranteed that the matrix consists of 24 zeroes and a single number one.\nOutput\nPrint the answer.\nExamples\nInput\n1 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\nOutput\n4")
    expr=("Input\nThe first line contains a non-empty string s - the sum Xenia needs to count. String s contains no spaces. It only contains digits and characters \"+\". Besides, string s is a correct sum of numbers 1, 2 and 3. String s is at most 100 characters long.\nOutput\nPrint the answer.\nExamples\nInput\n3+2+1\nOutput\n1+2+3")
    zeros="0 0 0 0 0\n"
    for statement,good,bad in [(matrix,"1 0 0 0 0\n"+zeros*4,[zeros*5,"1 1 0 0 0\n"+zeros*4]),
                                (expr,"3+2+1\n",["1++2","1+","12","4","+1"])]:
        ir=legacy_ir(statement);assert ir
        d=compile_ir(statement,legacy_ir(statement),{"samples":extract_samples(statement)})
        assert d["compiler"]["status"]=="draft_validated",d["compiler"]
        assert not d["constraint_review"]["uncited_attributes"]
        m=d["manifest"];validate_manifest(m)
        c=parse_stdin(m,good)
        for raw in bad:
            with pytest.raises(ValueError):parse_stdin(m,raw)
        cases=[*generate(m,2026,30),*hypothesis_cases(m,3,10),*[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")]]
        reduced=list(smaller(m,c));assert reduced
        assert all(complexity(m,x)<complexity(m,c) for x in reduced)
        cases.extend(reduced)
        if statement==expr:
            cases.extend(x["case"] for x in word_boundary_cases({"manifest":m,"reference":"s=input()\nprint(len(s))\n"},2026))
        for x in cases:
            assert parse_stdin(m,serialize(m,x))==x
            if statement==matrix:assert sum(v for row in x["matrix"] for v in row)==1
            else:assert all(t in ("1","2","3") for t in x["s"].split("+"))
        for level in ("minimum","maximum"):
            assert extent_matches(m,construct(m,9,level),level)
        if statement==expr:assert len(construct(m,9,"maximum")["s"])==99
        wrong=copy.deepcopy(m)
        if statement==matrix:wrong["fields"][0]["ones"]=26
        else:wrong["fields"][0]["separator"]="?"
        with pytest.raises(ValueError):validate_manifest(wrong)


def test_required_word_groups_and_long_word_generation():
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,smaller
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_test_plan import construct
    from algoxray.v4_preparation_quality import extent_matches
    from algoxray.v4_preparation_structured import word_boundary_cases
    statement=('Input\nThe first input line contains a non-empty string consisting of characters "0" and "1", which represents players. The length of the string does not exceed 100 characters. There\'s at least one player from each team present on the field.\nOutput\nPrint the answer.\nExamples\nInput\n01\nOutput\nNO')
    ir=legacy_ir(statement);assert ir
    # R6: this attribute was accepted only for one problem's exact sentence; with the literal
    # exceptions removed it has no general quotation rule and stays with review. Generation is unchanged.
    d=compile_ir(statement,ir);assert d["compiler"]["status"]=="needs_review" and any("required_groups" in b for b in d["compiler"]["blockers"]),d["compiler"]["blockers"]
    m=d["manifest"];f=m["fields"][0]
    assert f["required_groups"]==["0","1"]
    for raw in ("0","1","00000","11111"):
        with pytest.raises(ValueError):parse_stdin(m,raw)
    example=parse_stdin(m,"000000011")
    cases=[*generate(m,19,20),*hypothesis_cases(m,4,8),*smaller(m,example),
           *[construct(m,6,l) for l in ("minimum","maximum","near_limits","middle","varied")]]
    cases.extend(x["case"] for x in word_boundary_cases({"manifest":m,"reference":"s=input()\nprint(len(s)>7)\n"},2026))
    for c in cases:
        assert set(c["s"])=={"0","1"}
        assert parse_stdin(m,serialize(m,c))==c
    assert len(construct(m,3,"minimum")["s"])==2
    assert extent_matches(m,construct(m,3,"minimum"),"minimum")
    for g in (["0","01"],["a"],[],[""]):
        bad=copy.deepcopy(m);bad["fields"][0]["required_groups"]=g
        with pytest.raises(ValueError):validate_manifest(bad)
    text="Input\nA single line contains a non-empty word. This word consists of lowercase and uppercase English letters. The length of the word will not exceed 10^(3).\nOutput\nPrint the answer.\nExamples\nInput\na\nOutput\nA"
    ir=legacy_ir(text);assert ir
    m=compile_ir(text,ir)["manifest"]
    assert m["fields"][0]["max"]==1000
    assert len(construct(m,4,"maximum")["s"])==1000
    assert parse_stdin(m,"a"*1000)=={"s":"a"*1000}
    with pytest.raises(ValueError):parse_stdin(m,"a"*1001)
    legacy=copy.deepcopy(m);legacy.pop("schema_version")
    with pytest.raises(ValueError):validate_manifest(legacy)


def test_correlated_unique_lengths_not_independent_worst_case():
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,smaller
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_test_plan import construct
    m={"id":"correlated","title":"Correlated","statement":"Permutation and subset","schema_version":2,"output":"tokens",
       "fields":[{"name":"n","kind":"int","min":1,"max":100},{"name":"p","kind":"int","min":0,"max":100},
                 {"name":"a","kind":"ints","min":1,"max":100,"length_from":"p","max_from":"n","unique":True}],
       "lines":[["n"],["p","a"]],"relations":[{"left":"n","right":"p","op":"ge"}]}
    validate_manifest(m)
    c=parse_stdin(m,"3\n2 3 1")
    for x in [*generate(m,7,20),*hypothesis_cases(m,4,8),*smaller(m,c),
              *[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")]]:
        assert 0<=x["p"]<=x["n"] and len(x["a"])==x["p"] and len(set(x["a"]))==x["p"]
        assert all(1<=v<=x["n"] for v in x["a"])
        assert parse_stdin(m,serialize(m,x))==x
    for bad in ("1\n2 1 2","2\n2 1 1","2\n1 3"):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    for rel in ([],[{"left":"n","right":"p","op":"le"}]):
        bad=copy.deepcopy(m);bad["relations"]=rel
        with pytest.raises(ValueError):validate_manifest(bad)
    permutation=copy.deepcopy(m);permutation["fields"].pop(1);permutation["fields"][1]["length_from"]="n";permutation["lines"]=[["n"],["a"]];permutation.pop("relations")
    validate_manifest(permutation)
    for x in generate(permutation,2026,20):assert sorted(x["a"])==list(range(1,x["n"]+1))


def test_scaled_list_and_excluded_repeated_token_domains():
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,smaller
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_test_plan import construct
    from algoxray.v4_preparation_quality import extent_matches
    from algoxray.v4_preparation_structured import word_boundary_cases
    from algoxray.v4_contracts import word_value
    import random
    m={"id":"scaled","title":"Scaled list","statement":"Scaled bound","schema_version":2,"output":"tokens",
       "fields":[{"name":"n","kind":"int","min":1,"max":1000},{"name":"h","kind":"int","min":1,"max":1000},
                 {"name":"a","kind":"ints","min":1,"max":2000,"length_from":"n","max_from":"h","max_from_factor":2}],
       "lines":[["n","h"],["a"]]}
    validate_manifest(m)
    c=parse_stdin(m,"3 5\n5 6 10")
    for x in [*generate(m,7,20),*hypothesis_cases(m,4,8),*smaller(m,c),
              *[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")]]:
        assert len(x["a"])==x["n"] and all(1<=v<=2*x["h"] for v in x["a"])
        assert parse_stdin(m,serialize(m,x))==x
    assert construct(m,4,"maximum")["a"]==[2000]*1000
    for bad in ("2 3\n1 7","1 1\n3","0 5"):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    for factor in (0,-1,1.5,True,17):
        invalid=copy.deepcopy(m);invalid["fields"][2]["max_from_factor"]=factor
        with pytest.raises(ValueError):validate_manifest(invalid)
    invalid=copy.deepcopy(m);invalid["fields"][2].pop("max_from")
    with pytest.raises(ValueError):validate_manifest(invalid)
    text='Input\nThe input consists of a single non-empty string, consisting only of uppercase English letters, the string\'s length doesn\'t exceed 200 characters. It is guaranteed that before Vasya remixed the song, no word contained substring "WUB" in it; Vasya didn\'t change the word order. It is also guaranteed that initially the song had at least one word.\nOutput\nPrint original words.\nExamples\nInput\nAWUBB\nOutput\nA B'
    ir=legacy_ir(text);assert ir
    # R6: this attribute was accepted only for one problem's exact sentence; with the literal
    # exceptions removed it has no general quotation rule and stays with review. Generation is unchanged.
    d=compile_ir(text,ir);assert d["compiler"]["status"]=="needs_review" and any("exclude_repeated_token" in b for b in d["compiler"]["blockers"]),d["compiler"]["blockers"]
    m=d["manifest"];f=m["fields"][0]
    assert f["exclude_repeated_token"]=="WUB"
    c=parse_stdin(m,"AWUBWUBB")
    cases=[*generate(m,7,30),*hypothesis_cases(m,4,8),*smaller(m,c),
        *[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")]]
    cases.extend(x["case"] for x in word_boundary_cases({"manifest":m,"reference":"s=input()\nprint(s.replace('WUB',' '))\n"},2026))
    for x in cases:
        assert 1<=len(x["s"])<=200 and x["s"].replace("WUB","")
        assert parse_stdin(m,serialize(m,x))==x
    for bad in ("WUB","WUBWUB","WUB"*66,"abc"):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    for side in ("minimum","maximum"):assert extent_matches(m,construct(m,5,side),side)
    # Repair the exact excluded pattern, not arbitrary model input.
    from algoxray.v4_domain_shapes import repair_word
    assert repair_word(f,"WUBWUB").replace("WUB","")
    assert repair_word(f,"WUBWA")=="WUBWA"
    for token in ("","wub",1,"W"*17):
        bad=copy.deepcopy(m);bad["fields"][0]["exclude_repeated_token"]=token
        with pytest.raises(ValueError):validate_manifest(bad)


def test_positive_decimal_transition_domain():
    from algoxray.v4_domain_shapes import positive_decimal_steps
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,smaller
    from algoxray.v4_test_plan import construct
    from algoxray.v4_guidance import hypothesis_cases
    def simulate(n,k):
        for _ in range(k):n=n-1 if n%10 else n//10
        return n
    for n in [*range(2,5000),10**9,10**9-1,9999999]:
        k=positive_decimal_steps(n)
        assert simulate(n,k)>0 and simulate(n,k+1)==0
    statement=("You are given an integer number $$$n$$$.\nTanya will subtract one from it $$$k$$$ times.\n"
       "if the last digit of the number is non-zero, she decreases the number by one;\n"
       "if the last digit of the number is zero, she divides the number by 10 (i.e. removes the last digit).\n"
       "It is guaranteed that the result will be positive integer number.\n"
       "Input\nThe first line of the input contains two integer numbers $$$n$$$ and $$$k$$$ ($$$2 \\le n \\le 10^9$$$, $$$1 \\le k \\le 50$$$) - the number from which Tanya will subtract and the number of subtractions correspondingly.\n"
       "Output\nPrint the answer.\nExamples\nInput\n512 4\nOutput\n50")
    ir=legacy_ir(statement);assert ir["rows"][0][1]["positive_steps_from"]=="n"
    # R6: this attribute was accepted only for one problem's exact sentence; with the literal
    # exceptions removed it has no general quotation rule and stays with review. Generation is unchanged.
    d=compile_ir(statement,ir);assert d["compiler"]["status"]=="needs_review" and any("positive_steps_from" in b for b in d["compiler"]["blockers"]),d["compiler"]["blockers"]
    m=d["manifest"];validate_manifest(m)
    c=parse_stdin(m,"999999999 50")
    assert parse_stdin(m,"1000000000 9")=={"n":10**9,"k":9}
    for bad in ("1000000000 10","2 2","9 9","10 2","1 1","999999999 51"):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    for x in [*generate(m,2026,100),*hypothesis_cases(m,9,15),*smaller(m,c),
              *[construct(m,4,l) for l in ("minimum","maximum","near_limits","middle","varied")]]:
        assert simulate(x["n"],x["k"])>0 and parse_stdin(m,serialize(m,x))==x
    bad=copy.deepcopy(ir);del bad["rows"][0][1]["positive_steps_from"]
    bad["evidence"]=[e for e in bad["evidence"] if e["attribute"]!="positive_steps_from"]
    # R6: the template check is gone; without the transition attribute the stated guarantee is
    # unrepresented, so the draft must not be validated.
    weakened=compile_ir(statement,bad)
    assert weakened["compiler"]["status"]!="draft_validated",weakened["compiler"]
    for field in ("k","missing"):
        bad=copy.deepcopy(m);bad["fields"][1]["positive_steps_from"]=field
        with pytest.raises(ValueError):validate_manifest(bad)


def test_balanced_flow_generation_and_exact_source():
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,smaller
    from algoxray.v4_test_plan import construct
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_preparation_quality import extent_matches,finite_bodies
    from algoxray.v4_domain_shapes import flow_peak
    statement=("The tram is empty before it arrives at the first stop. Note that at each stop all exiting passengers exit before any entering passenger enters the tram.\n"
        "Input\nThe first line contains a single number n (2 <= n <= 1000) - the number of the tram's stops.\n"
        "Then n lines follow, each contains two integers ai and bi (0 <= ai, bi <= 1000) - the number of passengers that exits the tram at the i-th stop, and the number of passengers that enter the tram at the i-th stop. The stops are given from the first to the last stop in the order of tram's movement.\n"
        "The number of people who exit at a given stop does not exceed the total number of people in the tram immediately before it arrives at the stop. More formally, . This particularly means that a1 = 0.\n"
        "At the last stop, all the passengers exit the tram and it becomes empty. More formally, .\n"
        "No passenger will enter the train at the last stop. That is, bn = 0.\n"
        "Output\nPrint the answer.\nExamples\nInput\n4\n0 3\n2 5\n4 2\n4 0\nOutput\n6")
    ir=legacy_ir(statement);assert ir and ir["rows"][0][0]["flow_role"]=="out"
    # R6: this attribute was accepted only for one problem's exact sentence; with the literal
    # exceptions removed it has no general quotation rule and stays with review. Generation is unchanged.
    d=compile_ir(statement,ir);assert d["compiler"]["status"]=="needs_review" and any("flow_role" in b for b in d["compiler"]["blockers"]),d["compiler"]["blockers"]
    m=d["manifest"];validate_manifest(m)
    for raw in ("2\n1 0\n0 1","2\n0 2\n1 0","2\n0 1\n1 1","1\n0 0","2\n0 1001\n1001 0"):
        with pytest.raises(ValueError):parse_stdin(m,raw)
    example=parse_stdin(m,"4\n0 3\n2 5\n4 2\n4 0")
    assert flow_peak(m,example["cases"])==6
    maximum=construct(m,17,"maximum");minimum=construct(m,17,"minimum")
    assert maximum["t"]==1000 and flow_peak(m,maximum["cases"])==500000
    assert minimum["t"]==2 and flow_peak(m,minimum["cases"])==0
    assert extent_matches(m,maximum,"maximum") and extent_matches(m,minimum,"minimum")
    assert not finite_bodies(m)
    reduced=list(smaller(m,example));assert reduced
    # Hypothesis samples exercise conditional ranges without rejection.
    for c in [*generate(m,19,12),*hypothesis_cases(m,5,6),*reduced,maximum,minimum]:
        balance=0
        for row in c["cases"]:
            assert 0<=row["a"]<=min(1000,balance)
            assert 0<=row["b"]<=1000
            balance+=row["b"]-row["a"]
        assert balance==0 and c["cases"][-1]["b"]==0
        assert parse_stdin(m,serialize(m,c))==c
    bad=copy.deepcopy(ir);bad["rows"][0][1].pop("flow_role")
    bad["evidence"]=[x for x in bad["evidence"] if not (x["field"]=="b" and x["attribute"]=="flow_role")]
    with pytest.raises(CompileError,match="Balanced flow requires"):compile_ir(statement,bad)


def test_exact_large_decimal_integer_domain():
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate,smaller
    from algoxray.v4_test_plan import construct
    from algoxray.v4_guidance import hypothesis_cases
    from algoxray.v4_preparation_quality import extent_matches
    statement=("Input\nThe only line contains an integer n (1 <= n <= 10^(18)).\n"
      "Please do not use the %lld specificator to read or write 64-bit numbers in \u0421++. It is preferred to use the cin, cout streams or the %I64d specificator.\n"
      "Output\nPrint the answer.\nExamples\nInput\n1000000000000000000\nOutput\nNO")
    ir=legacy_ir(statement);assert ir
    d=compile_ir(statement,ir);assert d["compiler"]["status"]=="draft_validated",d["compiler"]
    m=d["manifest"];f=m["fields"][0];validate_manifest(m)
    assert f["decimal_min"]=="1" and f["decimal_max"]=="1000000000000000000"
    for value in ("1","9007199254740993","999999999999999999","1000000000000000000"):
        assert parse_stdin(m,value)=={"n":value}
        assert serialize(m,{"n":value}).strip()==value
    for bad in ("0","-1","00","01","1000000000000000001","9999999999999999999","1.2","1e18"):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    c=parse_stdin(m,"1000000000000000000")
    cases=[*generate(m,2026,20),*hypothesis_cases(m,5,10),*smaller(m,c),
           *[construct(m,5,l) for l in ("minimum","maximum","near_limits","middle","varied")]]
    assert all(type(x["n"]) is str and 1<=int(x["n"])<=10**18 and parse_stdin(m,serialize(m,x))==x for x in cases)
    for side in ("minimum","maximum"):assert extent_matches(m,construct(m,4,side),side)
    assert not extent_matches(m,{"n":"9"},"minimum")
    for change in ({"decimal_max":10**18},{"decimal_max":"01"},{"max":18},{"alphabet":"1234567890"},{"decimal_min":"0"}):
        bad=copy.deepcopy(m);bad["fields"][0].update(change)
        with pytest.raises(ValueError):validate_manifest(bad)
    bad=copy.deepcopy(ir);bad["rows"][0][0].pop("decimal_max");bad["rows"][0][0].pop("decimal_min")
    bad["evidence"]=[e for e in bad["evidence"] if not e["attribute"].startswith("decimal_")]
    # R6: without the decimal attributes the range lowers to an exact Python integer field
    # (no precision loss), so it stays validated and still enforces the cited bounds.
    weakened=compile_ir(statement,bad)
    assert weakened["compiler"]["status"]=="draft_validated",weakened["compiler"]
    wm=weakened["manifest"];assert wm["fields"][0]=={"name":"n","kind":"int","min":1,"max":10**18}
    assert parse_stdin(wm,"1000000000000000000")=={"n":10**18}
    for raw in ("1000000000000000001","0"):
        with pytest.raises(ValueError):parse_stdin(wm,raw)


def test_large_counted_array_exact_capacity():
    from algoxray.v4_contracts import validate_manifest,generate,parse_stdin,serialize
    from algoxray.v4_test_plan import construct
    from algoxray.v4_guidance import hypothesis_cases
    statement=("Input\nThe first line contains integer n (1 <= n <= 10^(5)).\n"
               "The second line contains n integers a1, a2, ..., an (1 <= ai <= 10^(9)).\n"
               "Output\nPrint the answer.\nExamples\nInput\n2\n1 2\nOutput\n2")
    ir=legacy_ir(statement);assert ir
    d=compile_ir(statement,ir);assert d["compiler"]["status"]=="draft_validated"
    m=d["manifest"];assert m["fields"][0]["max"]==100000 and m["fields"][1]["max"]==10**9
    largest=construct(m,9,"maximum");raw=serialize(m,largest)
    assert largest["n"]==len(largest["a"])==100000 and len(raw.encode())>1000000
    assert parse_stdin(m,raw)==largest
    assert parse_stdin(m,raw[:-1])==largest
    for bad in ("100001\n"+"1 "*100001,"100000\n"+"1 "*99999,"2\n1 1000000001"):
        with pytest.raises(ValueError):parse_stdin(m,bad)
    for c in [*generate(m,19,3),*hypothesis_cases(m,19,3)]:
        assert parse_stdin(m,serialize(m,c))==c
    # Same infrastructure supports 150,000 elements within its byte budget.
    m=copy.deepcopy(m);m["fields"][0]["max"]=150000;m["fields"][1]["max"]=100
    c=construct(m,19,"maximum");assert len(c["a"])==150000
    assert parse_stdin(m,serialize(m,c))==c
    too_many=copy.deepcopy(m);too_many["fields"].append({**m["fields"][1],"name":"b"})
    too_many["lines"].append(["b"])
    with pytest.raises(ValueError,match="item count"):validate_manifest(too_many)
    too_big=copy.deepcopy(m);too_big["fields"][1]["max"]=10**15
    with pytest.raises(ValueError,match="input size"):validate_manifest(too_big)


def test_large_short_token_rows_preserve_leading_zero():
    from algoxray.v4_contracts import validate_manifest,generate,parse_stdin,serialize
    from algoxray.v4_test_plan import construct
    statement=('Input\nThe first line of the input contains an integer n (1 <= n <= 100000) - the number of magnets. Then n lines follow. The i-th line (1 <= i <= n) contains either characters "01", if Mike put the i-th magnet in the "plus-minus" position, or characters "10", if Mike put the magnet in the "minus-plus" position.\n'
               'Output\nPrint the answer.\nExamples\nInput\n2\n01\n10\nOutput\n2')
    ir=legacy_ir(statement);assert ir
    draft=compile_ir(statement,ir);assert draft["compiler"]["status"]=="draft_validated"
    m=draft["manifest"];assert m["repeat"]=={"min":1,"max":100000}
    c=construct(m,2,"maximum");assert c["t"]==len(c["cases"])==100000
    assert parse_stdin(m,serialize(m,c))==c
    assert parse_stdin(m,"2\n01\n10")=={"t":2,"cases":[{"magnet":"01"},{"magnet":"10"}]}
    for raw in ("1\n1","1\n00","2\n01","100001\n01"):
        with pytest.raises(ValueError):parse_stdin(m,raw)
    bad=copy.deepcopy(m);bad["fields"][0].update(min=3,max=3,choices=["001","100"])
    with pytest.raises(ValueError,match="repeat"):validate_manifest(bad)


def not_validated(statement,ir):
    """R6: a source variant the frozen IR does not describe must not come out validated."""
    try:d=compile_ir(statement,ir,{"samples":extract_samples(statement)})
    except CompileError as exc:return "rejected: "+str(exc)
    assert d["compiler"]["status"]!="draft_validated",(statement[:80],d["compiler"])
    return d["compiler"]["blockers"]

def drop_attribute(ir,attribute):
    bad=copy.deepcopy(ir)
    for row in bad["rows"]:
        for f in row:f.pop(attribute,None)
    bad["evidence"]=[e for e in bad["evidence"] if e["attribute"]!=attribute]
    return bad

def test_variants_and_dropped_constraints_are_not_validated_without_templates():
    # R6: these used to be refused by explicit_unsupported (a template gate). General rules must keep them in review.
    words=dependent_word_statements()
    same=words[0][0]
    not_validated(same.replace("Latin letters.","Latin letters. The strings contain distinct letters."),legacy_ir(same))
    stones=words[1][0]
    # A string with one character per counted item: dropping length_from must block (checker finding C1).
    for source in (stones,stones.replace("\nOutput"," Adjacent stones may share a color.\nOutput",1)):
        blockers=not_validated(source,drop_attribute(legacy_ir(stones),"length_from"))
        assert any("length_from: n on s" in b for b in blockers),blockers
    # The full draft stays validated: the rule only fires when the dependency is missing.
    d=compile_ir(stones,legacy_ir(stones),{"samples":extract_samples(stones)})
    assert d["compiler"]["status"]=="draft_validated",d["compiler"]
    matrix=("Input\nThe input consists of five lines, each line contains five integers: the j-th integer in the i-th line of the input represents the element of the matrix that is located on the intersection of the i-th row and the j-th column. It is guaranteed that the matrix consists of 24 zeroes and a single number one.\nOutput\nPrint the answer.\nExamples\nInput\n1 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\n0 0 0 0 0\nOutput\n4")
    expr=("Input\nThe first line contains a non-empty string s - the sum Xenia needs to count. String s contains no spaces. It only contains digits and characters \"+\". Besides, string s is a correct sum of numbers 1, 2 and 3. String s is at most 100 characters long.\nOutput\nPrint the answer.\nExamples\nInput\n3+2+1\nOutput\n1+2+3")
    # (A "25 zeroes and a single one" variant contradicts the 5x5 shape itself; the exact-one draft is its only reading.)
    not_validated(matrix.replace("24 zeroes and a single number one","23 zeroes and two numbers one"),legacy_ir(matrix))
    not_validated(expr.replace("String s is at most","String s has distinct terms. String s is at most"),legacy_ir(expr))
    positive=("You are given an integer number $$$n$$$.\nTanya will subtract one from it $$$k$$$ times.\n"
       "if the last digit of the number is non-zero, she decreases the number by one;\n"
       "if the last digit of the number is zero, she divides the number by 10 (i.e. removes the last digit).\n"
       "It is guaranteed that the result will be positive integer number.\n"
       "Input\nThe first line of the input contains two integer numbers $$$n$$$ and $$$k$$$ ($$$2 \\le n \\le 10^9$$$, $$$1 \\le k \\le 50$$$) - the number from which Tanya will subtract and the number of subtractions correspondingly.\n"
       "Output\nPrint the answer.\nExamples\nInput\n512 4\nOutput\n50")
    not_validated(positive.replace("divides the number by 10","divides the number by 2"),legacy_ir(positive))
    tram=("The tram is empty before it arrives at the first stop. Note that at each stop all exiting passengers exit before any entering passenger enters the tram.\n"
        "Input\nThe first line contains a single number n (2 <= n <= 1000) - the number of the tram's stops.\n"
        "Then n lines follow, each contains two integers ai and bi (0 <= ai, bi <= 1000) - the number of passengers that exits the tram at the i-th stop, and the number of passengers that enter the tram at the i-th stop. The stops are given from the first to the last stop in the order of tram's movement.\n"
        "The number of people who exit at a given stop does not exceed the total number of people in the tram immediately before it arrives at the stop. More formally, . This particularly means that a1 = 0.\n"
        "At the last stop, all the passengers exit the tram and it becomes empty. More formally, .\n"
        "No passenger will enter the train at the last stop. That is, bn = 0.\n"
        "Output\nPrint the answer.\nExamples\nInput\n4\n0 3\n2 5\n4 2\n4 0\nOutput\n6")
    not_validated(tram.replace("No passenger will enter","Some passenger will enter"),legacy_ir(tram))
