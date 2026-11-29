import copy,itertools,random
import pytest
from algoxray.v4_domain_grammar import GrammarPlan,IntervalSet,LEVELS,MAX_INPUT

def i(name,lo,hi,**kw):return {"name":name,"ranges":[[lo,hi]],**kw}
def line(*fs):return {"line":list(fs)}
def repeat(name,count,*body):return {"repeat":{"name":name,"count":{"ref":count},"body":list(body)}}
def plan(*steps):return GrammarPlan.compile({"steps":list(steps)})
def test_header_and_records():
    p=plan(line(i("s",1,10),i("n",1,4)),repeat("rows","n",line(i("x",1,10),i("y",0,10))))
    c=p.parse("3 2\n1 4\n6 0\n")
    assert c=={"s":3,"n":2,"rows":[{"x":1,"y":4},{"x":6,"y":0}]}
    assert p.serialize(c)=="3 2\n1 4\n6 0\n"
    for bad in ("3 0\n","3 2\n1 4\n","3 1\n1 -1\n","3 1\n1 0 2\n","3 1\n1 0\n9\n"):
        with pytest.raises(ValueError):p.parse(bad)
    with pytest.raises(ValueError):p.validate({**c,"n":True})
    with pytest.raises(ValueError):p.validate({**c,"rows":[{"x":1,"y":0,"extra":1},{"x":6,"y":0}]})
    for l in LEVELS:
        c=p.construct(17,l);assert p.parse(p.serialize(c))==c
    c=p.construct(1,"maximum")
    for x in p.smaller(c):assert p.complexity(x)<p.complexity(c) and p.parse(p.serialize(x))==x
    assert any(x["n"]<c["n"] for x in p.smaller(c))

def test_union_and_sum_dependencies():
    u=plan(line(i("n",1,4)),line({"name":"a","ranges":[[-1,-1],[1,3]],"length":{"ref":"n"}}))
    assert u.parse("4\n-1 1 2 3")["a"]==[-1,1,2,3]
    with pytest.raises(ValueError):u.parse("1\n0")
    for seed in range(20):
        for l in LEVELS:
            c=u.construct(seed,l);assert set(c["a"])<={-1,1,2,3}
    p=plan(line(i("n",1,4)),line(i("a",1,3,length={"ref":"n"},sum_max=5)),line(i("m",1,3)),line(i("q",1,5,length={"ref":"m"},upper={"sum":"a"})))
    # Enumerate the full small legal domain independently. Every input in
    # the exact finite oracle must survive; every illegal one must fail.
    valid=invalid=0
    for n in range(1,5):
        for a in itertools.product(range(1,4),repeat=n):
            for m in (1,2):
                for q in itertools.product(range(1,6),repeat=m):
                    c={"n":n,"a":list(a),"m":m,"q":list(q)}
                    legal=sum(a)<=5 and all(x<=sum(a) for x in q)
                    if legal:
                        assert p.parse(p.serialize(c))==c;valid+=1
                    else:
                        with pytest.raises(ValueError):p.validate(c)
                        invalid+=1
    assert valid>100 and invalid>100
    for seed in range(20):
        for l in LEVELS:
            c=p.construct(seed,l);assert sum(c["a"])<=5 and max(c["q"])<=sum(c["a"])
    c=p.construct(0,"maximum");assert sum(c["a"])==5 and c["n"]==4
    assert p.extent_matches(c,"maximum") and not p.extent_matches(c,"minimum")
    small=list(p.smaller(c));assert small and any(x["n"]<c["n"] for x in small)
    for x in small:assert p.complexity(x)<p.complexity(c) and max(x["q"])<=sum(x["a"])

def test_nested_lexical_scope():
    p=plan(line(i("n",1,3)),repeat("groups","n",
        line(i("m",1,4)),repeat("members","m",line(i("v",1,3,upper={"ref":"n"})))))
    raw="2\n1\n2\n2\n1\n2\n"
    c=p.parse(raw);assert c=={"n":2,"groups":[{"m":1,"members":[{"v":2}]},{"m":2,"members":[{"v":1},{"v":2}]}]}
    assert p.serialize(c)==raw
    with pytest.raises(ValueError):p.parse("2\n1\n3\n1\n1\n")
    for level in LEVELS:
        case=p.construct(7,level);assert p.parse(p.serialize(case))==case
    with pytest.raises(ValueError,match="earlier"):plan(line(i("n",1,3)),repeat("groups","n",line(i("m",1,4))),line(i("k",1,3,upper={"ref":"m"})))
    with pytest.raises(ValueError,match="shadowed"):plan(line(i("n",1,3)),repeat("groups","n",line(i("n",1,4))))

@pytest.mark.parametrize("spec",[
 {"steps":[line(i("n",1,10)),line(i("a",1,3,length={"ref":"n"},sum_max=9))]},
 {"steps":[line(i("a",-1,3,length=3,sum_max=7))]},
 {"steps":[line(i("x",0,5)),line(i("y",1,5,upper={"ref":"x"}))]},
 {"steps":[line(i("x",1,5,upper={"ref":"later"})),line(i("later",1,5))]},
 {"steps":[line({"name":"a","ranges":[[-1,1],[1,3]]})]},
 {"steps":[line({"name":"a","ranges":[[True,3]]})]},
 {"steps":[line(i("n",1,150001)),line(i("a",1,3,length={"ref":"n"}))]},
 {"steps":[line(i("n",1,150000)),line(i("a",1,10**15,length={"ref":"n"}))]},
 {"steps":[line(i("n",1,150000)),line(i("a",1,1,length={"ref":"n"})),line(i("b",1,1,length={"ref":"n"}))]},
 {"steps":[line(i("n",1,1000)),repeat("rows","n",line(i("m",1,1000)),repeat("nested","m",line(i("a",1,1))))]},
 {"steps":[line({**i("a",1,3),"predicate":"lambda x:True"})]},
 {"steps":[line(i("a",1,3)),{"repeat":{"name":"a","count":{"ref":"a"},"body":[line(i("b",1,2))]}}]},
])
def test_invalid_grammar_rejected_before_allocation(spec):
    with pytest.raises(ValueError):GrammarPlan.compile(spec)

def test_snapshot_and_strategy():
    spec={"steps":[line(i("n",1,3)),line(i("a",1,3,length={"ref":"n"}))]}
    p=GrammarPlan.compile(spec);spec["steps"][0]["line"][0]["ranges"][0][1]=1
    assert p.construct(1,"maximum")["n"]==3
    from hypothesis import given,settings
    @given(p.strategy())
    @settings(max_examples=12,deadline=None)
    def check(c):assert p.parse(p.serialize(c))==c
    check()


def test_simple_v2_adapter_preserves_exact_legacy_wire_and_validity(monkeypatch):
    from algoxray import v4_domain_adapter
    from algoxray.v4_contracts import validate_manifest,validate_case,serialize,parse_stdin,generate
    from algoxray.v4_test_plan import construct
    real=v4_domain_adapter.project_simple_v2
    m={"schema_version":2,"id":"migration_check","title":"Migration check",
       "statement":"Synthetic legacy layout","output":"tokens",
       "fields":[{"name":"n","kind":"int","min":0,"max":4},
                 {"name":"a","kind":"ints","min":-2,"max":4,"length_from":"n"},
                 {"name":"b","kind":"int","min":-3,"max":3}],
       "lines":[["n","a","b"]]}
    validate_manifest(m);assert real(m) is not None
    # In particular, preserve the old empty-list field slot on the wire.
    assert serialize(m,{"n":0,"a":[],"b":1})=="0  1\n"
    for repeat_bounds in (None,{"min":1,"max":3}):
        manifest=copy.deepcopy(m)
        if repeat_bounds:manifest["repeat"]=repeat_bounds
        validate_manifest(manifest)
        cases=[*generate(manifest,2026,12),*[construct(manifest,9,l) for l in LEVELS]]
        assert real(manifest) is not None
        for c in cases:
            native=serialize(manifest,c);assert parse_stdin(manifest,native)==c
            with monkeypatch.context() as ctx:
                ctx.setattr(v4_domain_adapter,"project_simple_v2",lambda _:None)
                assert serialize(manifest,c)==native and parse_stdin(manifest,native)==c
                assert validate_case(manifest,c)==c
            with pytest.raises(ValueError):parse_stdin(manifest,native+"9\n")
        bad=copy.deepcopy(cases[0]);body=bad["cases"][0] if repeat_bounds else bad;body["b"]=True
        for project in (real,lambda _:None):
            with monkeypatch.context() as ctx:
                ctx.setattr(v4_domain_adapter,"project_simple_v2",project)
                with pytest.raises(ValueError):validate_case(manifest,bad)
    # No semantics are silently discarded to make a legacy manifest fit.
    for attrs in ({"sorted":True},{"unique":True},{"max_from":"n"},{"max_from_factor":2}):
        special=copy.deepcopy(m);special["fields"][1].update(attrs)
        assert real(special) is None
    special=copy.deepcopy(m);special["relations"]=[{"left":"n","right":"b","op":"le"}]
    assert real(special) is None
