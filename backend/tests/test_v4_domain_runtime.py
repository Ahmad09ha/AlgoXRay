"""Independent oracle checks for the common domain kernel."""
import copy
import itertools
import random
import operator
import pytest
from algoxray.v4_contracts import validate_manifest,validate_case,generate,parse_stdin,serialize
from algoxray.v4_domain_runtime import DomainRuntime
from algoxray.v4_test_plan import construct
from algoxray.v4_guidance import hypothesis_cases
from algoxray.v4_preparation_quality import extent_matches

OPS={"lt":operator.lt,"le":operator.le,"gt":operator.gt,"ge":operator.ge,"eq":operator.eq}
def scalar(name,lo,hi):return {"name":name,"kind":"int","min":lo,"max":hi}
def rel(a,b,op):return {"left":a,"right":b,"op":op}
def manifest(fields,relations=()):
    return {"schema_version":2,"id":"domain_proof","title":"Domain proof","statement":"Synthetic finite-domain test",
            "output":"tokens","fields":fields,"lines":[[f["name"]] for f in fields],"relations":list(relations)}
def legal_prefixes(fields,relations):
    # Exhaustive independent definition, not the implementation's bounds.
    prefixes=[{}]
    for f in fields:
        if f["kind"]!="int":break
        next_prefix=[]
        for p in prefixes:
            valid=[]
            for value in range(f["min"],f["max"]+1):
                if all(OPS[r["op"]](p[r["left"]],value) for r in relations if r["right"]==f["name"]):
                    valid.append({**p,f["name"]:value})
            if not valid:return None
            next_prefix.extend(valid)
        prefixes=next_prefix
    return prefixes

def test_transitive_correlations_and_list_constructibility():
    fs=[scalar("n",1,5),scalar("p",1,5),scalar("q",1,5),
        {"name":"a","kind":"ints","min":1,"max":5,"length_from":"q","max_from":"n","unique":True}]
    rs=[rel("n","p","eq"),rel("n","q","le"),rel("p","q","ge")]
    m=manifest(fs,rs);validate_manifest(m)
    runtime=DomainRuntime(m)
    def check(c):
        assert c["n"]==c["p"]==c["q"]==len(c["a"])
        assert sorted(c["a"])==list(range(1,c["n"]+1))
        assert parse_stdin(m,serialize(m,c))==c
    for c in [*generate(m,7,20),*hypothesis_cases(m,7,12),*[construct(m,7,l) for l in ("minimum","maximum","near_limits","middle","varied")]]:check(c)
    assert extent_matches(m,construct(m,7,"minimum"),"minimum")
    assert extent_matches(m,construct(m,7,"maximum"),"maximum")
    for bad in ({"n":2,"p":3,"q":2,"a":[1,2]},{"n":2,"p":2,"q":2,"a":[1,1]},
                {"n":2,"p":2,"q":3,"a":[1,2,3]},{"n":True,"p":1,"q":1,"a":[1]}):
        with pytest.raises(ValueError):runtime.validate(bad)
    # The runtime snapshots its input, and is not a cache keyed by mutable dict identity.
    m=copy.deepcopy(m);m["fields"][0]["max"]=1
    assert runtime.validate({"n":5,"p":5,"q":5,"a":[1,2,3,4,5]})
    with pytest.raises(ValueError):validate_case(m,{"n":5,"p":5,"q":5,"a":[1,2,3,4,5]})
    bad=manifest(fs,rs[:2])
    with pytest.raises(ValueError,match="Unique list"):validate_manifest(bad)

def test_scalar_proof_against_exhaustive_small_domains():
    # R7: a declared value without a legal completion no longer rejects the manifest when the
    # closure of the relations lets generation avoid it; validation stays exact either way.
    rng=random.Random(2026);accepted=rejected=planned=0
    for _ in range(300):
        fs=[]
        for name in ("a","b","c","d"):
            lo=rng.randint(-2,2);fs.append(scalar(name,lo,rng.randint(lo,3)))
        rs=[rel(x["name"],y["name"],rng.choice(tuple(OPS))) for i,y in enumerate(fs) for x in fs[:i] if rng.random()<0.4]
        m=manifest(fs,rs);legal=legal_prefixes(fs,rs)
        solutions=[dict(zip("abcd",v)) for v in itertools.product(*(range(f["min"],f["max"]+1) for f in fs))
                   if all(OPS[r["op"]](dict(zip("abcd",v))[r["left"]],dict(zip("abcd",v))[r["right"]]) for r in rs)]
        if legal is None:
            if not solutions:
                with pytest.raises(ValueError,match="constructible interval"):validate_manifest(m)
                rejected+=1;continue
            try:validate_manifest(m)
            except ValueError:rejected+=1;continue
            planned+=1
            for c in generate(m,17,4):assert c in solutions
        else:
            validate_manifest(m);accepted+=1
            assert legal
            for c in generate(m,17,4):assert c in legal
    assert accepted>40 and rejected>20 and planned>20

def test_list_proof_never_admits_an_impossible_prefix():
    rng=random.Random(991);admitted=rejected=0
    for _ in range(240):
        fs=[scalar("u",rng.randint(-2,0),rng.randint(1,4)),scalar("v",rng.randint(-1,1),rng.randint(2,5)),scalar("n",0,rng.randint(1,4))]
        rs=[rel(x["name"],y["name"],rng.choice(tuple(OPS))) for i,y in enumerate(fs) for x in fs[:i] if rng.random()<0.4]
        legal=legal_prefixes(fs,rs)
        if legal is None:continue
        f={"name":"a","kind":"ints","min":-2,"max":10,"length_from":"n","unique":True}
        if rng.random()<0.75:f["min_from"]="u"
        if rng.random()<0.75:f.update(max_from="v",max_from_factor=rng.randint(1,3))
        m=manifest(fs+[f],rs)
        # A conservative proof may reject a valid affine domain, but may
        # never accept a prefix with an impossible element range/cardinality.
        valid=all(max(-2,p.get(f.get("min_from"),-2))+max(1,p["n"])-1 <= min(10,p.get(f.get("max_from"),10)*f.get("max_from_factor",1)) for p in legal)
        try:validate_manifest(m)
        except ValueError:rejected+=1;continue
        admitted+=1;assert valid,(fs,rs,f)
        for c in generate(m,19,3):assert parse_stdin(m,serialize(m,c))==c
    assert admitted>10 and rejected>10

def test_transitive_shifted_element_ranges():
    # Previous independent interval checks rejected a correlated interval.
    fs=[scalar("low",1,4),scalar("high",1,4),{"name":"a","kind":"ints","min":1,"max":4,"length":1,"min_from":"low","max_from":"high","unique":True}]
    m=manifest(fs,[rel("low","high","eq")]);validate_manifest(m)
    for c in generate(m,3,10):assert c["a"]==[c["low"]]==[c["high"]]
    with pytest.raises(ValueError,match="Element bounds"):validate_manifest(manifest(fs,[]))
