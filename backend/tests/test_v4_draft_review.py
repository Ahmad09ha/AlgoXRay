import copy,hashlib
import pytest
from algoxray.v4_draft_review import review_draft,validate_provenance
from algoxray.v4_contracts import validate_package
M={"id":"n","title":"n","statement":"Read n, where 0 <= n <= 2. Print n.","fields":[{"name":"n","kind":"int","min":0,"max":2}],"lines":[["n"]],"output":"tokens"}
E=[{"field":"n","attribute":a,"quote":"0 <= n <= 2"} for a in ("min","max")]
def package():
    return {"manifest":copy.deepcopy(M),"reference":"ref","controls":[{"case":{"n":0},"expected":"0"},{"case":{"n":2},"expected":"2"}]}

def test_quotations_preserve_source_and_do_not_claim_semantics():
    r=review_draft(M["statement"],M,E,[])
    assert r["uncited_attributes"]==[] and r["provenance"]["unresolved"]==[]
    assert all(x["status"]=="literal_present_requires_semantic_review" for x in r["checks"])
    p=package();p["provenance"]=r["provenance"]
    assert validate_package(p)==p
    p["manifest"]["statement"]+=" changed"
    with pytest.raises(ValueError,match="hash"):validate_package(p)

def test_fabricated_quote_missing_attribute_and_unresolved_are_blocked():
    bad=[{**x,"quote":"n is between zero and two"} for x in E]
    r=review_draft(M["statement"],M,bad,[])
    assert len(r["uncited_attributes"])==2
    p=package();p["provenance"]=r["provenance"]
    with pytest.raises(ValueError):validate_package(p)
    p["provenance"]=review_draft(M["statement"],M,E,["Need human decision"])["provenance"]
    with pytest.raises(ValueError,match="Resolve draft"):validate_package(p)

def test_manual_packages_remain_compatible_and_extra_fields_rejected():
    assert validate_package(package())
    with pytest.raises(ValueError):review_draft(M["statement"],M,[{"field":"n","attribute":"exec","quote":"n"}],[])

def test_variable_length_quote_is_not_replaced_by_fixed_length():
    m={**M,"fields":[M["fields"][0],{"name":"a","kind":"ints","min":0,"max":2,"length_from":"n"}],"lines":[["n"],["a"]],"statement":"Read n with 0 <= n <= 2, then exactly n integers from 0 to 2."}
    r=review_draft(m["statement"],m,[{"field":"a","attribute":"length_from","quote":"exactly n integers"}],[])
    assert r["checks"][0]["declared_value"]=="n"
    assert not any(x=="a.length_from" for x in r["uncited_attributes"])

def test_repeated_word_grammar_and_source_equivalence():
    from algoxray.v4_draft_review import repeated_word_draft,sample_issues,resolve_semantic_review
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize
    from algoxray.v4_intake import prepare_problem
    statement="Input The first line contains an integer n (1 ≤ n ≤ 100). Each of the following n lines contains one word. All the words consist of lowercase Latin letters and possess the lengths of from 1 to 100 characters. Output Print n lines."
    old={**M,"schema_version":2,"statement":statement,
         "fields":[{"name":"n","kind":"int","min":1,"max":100},{"name":"words","kind":"word","min":1,"max":100,"alphabet":"abcdefghijklmnopqrstuvwxyz"}],"lines":[["n"],["words"]]}
    m,evidence=repeated_word_draft(statement,old)
    validate_manifest(m)
    sample="4\nword\nlocalization\ninternationalization\npneumonoultramicroscopicsilicovolcanoconiosis\n"
    intake=prepare_problem("text",text=statement,samples=[{"stdin":sample,"stdout":"word\nl10n\ni18n\np43s"}])["intake"]
    assert sample_issues(old,intake)
    assert not sample_issues(m,intake)
    assert parse_stdin(m,sample)["t"]==4
    large="100\n"+"a"*100+"\n"+("z"*100+"\n")*99
    assert serialize(m,parse_stdin(m,large))==large
    with pytest.raises(ValueError):parse_stdin(m,"101\n"+"a\n"*101)
    checked=review_draft(statement,m,evidence,[])
    assert checked["uncited_attributes"]==[]
    p={"manifest":m,"intake":intake,"provenance":checked["provenance"],"reference":"ref",
       "controls":[{"case":parse_stdin(m,sample),"expected":"word\nl10n\ni18n\np43s"},{"case":parse_stdin(m,"1\nword\n"),"expected":"word"}]}
    assert validate_package(p,allow_pending_review=True)==p
    with pytest.raises(ValueError,match="Resolve draft"):validate_package(p)
    approved=resolve_semantic_review(p)
    assert approved["provenance"]["semantic_review"]
    assert approved["provenance"]["evidence"]==evidence
    assert validate_package(approved)==approved
    p["provenance"]["unresolved"].append("Unknown cross-case requirement")
    with pytest.raises(ValueError,match="Resolve draft"):validate_package(resolve_semantic_review(p))
    invalid=copy.deepcopy(approved);invalid["manifest"]["fields"][0]["alphabet"]="ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    with pytest.raises(ValueError,match="unmatched"):validate_provenance(invalid)
    assert repeated_word_draft(statement.replace("characters. Output","characters. Additional constraint. Output"),old) is None

def test_sample_feedback_retry_and_draft_save_does_not_approve(monkeypatch,tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from algoxray import v4_api
    from algoxray.v4_intake import prepare_problem
    statement="Read count 1 to 4. Then read count words, each 1 to 9 lowercase Latin letters. Print them."
    bad={"schema_version":2,"id":"words","title":"Words","statement":statement,
         "fields":[{"name":"count","kind":"int","min":1,"max":4},{"name":"word","kind":"word","min":1,"max":9,"alphabet":"abcdefghijklmnopqrstuvwxyz"}],
         "lines":[["count"],["word"]],"output":"tokens"}
    good={**bad,"fields":[bad["fields"][1]],"lines":[["word"]],"repeat":{"min":1,"max":4}}
    evidence=[{"field":"word","attribute":a,"quote":"1 to 9"} for a in ("min","max")]+[{"field":"word","attribute":"alphabet","quote":"lowercase Latin letters"}]
    initial={"manifest":bad,"evidence":evidence+[{"field":"count","attribute":a,"quote":"1 to 4"} for a in ("min","max")],"unresolved":[]}
    final={"manifest":good,"evidence":evidence,"unresolved":[]}
    contexts=[]
    class Provider:
        def propose(self,task,context,schema):
            contexts.append(context)
            return initial if len(contexts)==1 else final
    monkeypatch.setattr(v4_api,"provider_for",lambda *a,**k:Provider())
    monkeypatch.setenv("ALGOXRAY_V4_PACKAGE_STORE",str(tmp_path/"packages"))
    app=FastAPI();app.include_router(v4_api.router_for(lambda req:None,"test-token"))
    c=TestClient(app);headers={"X-AlgoXRay-Token":"test-token"}
    intake=prepare_problem("text",text=statement,samples=[{"stdin":"2\na\nb\n","stdout":"a\nb\n"}])["intake"]
    response=c.post("/api/v4/packages/draft",headers=headers,json={"statement":statement,"schema_version":2,"intake":intake})
    assert response.status_code==200,response.text
    assert len(contexts)==2 and "Sample 1" in contexts[1]["repair_feedback"][0]
    data=response.json()
    assert data["manifest"]==good
    p={"manifest":good,"intake":intake,"provenance":data["provenance"],"reference":"print('x')",
       "controls":[{"case":{"t":1,"cases":[{"word":"a"}]},"expected":"a"},{"case":{"t":2,"cases":[{"word":"a"},{"word":"b"}]},"expected":"a\nb"}]}
    response=c.post("/api/v4/packages/draft/preflight",headers=headers,json={"package":p})
    assert response.status_code==200 and not response.json()["already_approved"]
    assert response.json()["unresolved"]
    assert not (tmp_path/"packages").exists()
    assert c.post("/api/v4/packages/approve",headers=headers,json={"package":p}).status_code==403
    # Arbitrary pending requirements remain blocked even with an owner confirmation.
    p["provenance"]["unresolved"].append("Unresolved cross-case semantics")
    assert c.post("/api/v4/packages/approve",headers=headers,json={"package":p,"owner_reviewed":True}).status_code==422


def test_binary_repeated_rows_preserve_duplicates_and_full_count():
    from algoxray.v4_draft_review import repeated_binary_rows_draft,sample_issues,resolve_semantic_review
    from algoxray.v4_contracts import validate_manifest,parse_stdin,serialize,generate
    from algoxray.v4_intake import prepare_problem
    statement=("Input\nThe first input line contains a single integer n (1\u2009\u2264\u2009n\u2009\u2264\u20091000) "
               "\u2014 the number of problems in the contest. Then n lines contain three integers each, "
               "each integer is either 0 or 1. If the first number in the line equals 1, then Petya is sure about the problem's solution, otherwise he isn't sure. "
               "The second number shows Vasya's view on the solution, the third number shows Tonya's view. "
               "The numbers on the lines are separated by spaces.\nOutput\nPrint a single integer.")
    bad={**M,"schema_version":2,"statement":statement,"fields":[{"name":"flags","kind":"ints","min":0,"max":1,"length":3,"unique":True}],"lines":[["flags"]],"repeat":{"min":1,"max":100}}
    with pytest.raises(ValueError,match="Unique list"):validate_manifest(bad)
    m,evidence=repeated_binary_rows_draft(statement,bad)
    assert m["repeat"]=={"min":1,"max":1000}
    validate_manifest(m)
    samples=[{"stdin":"3\n1 1 0\n1 1 1\n1 0 0","stdout":"2"},{"stdin":"2\n1 0 0\n0 1 1","stdout":"1"}]
    intake=prepare_problem("text",text=statement,samples=samples)["intake"]
    assert not sample_issues(m,intake)
    large="1000\n"+"1 1 1\n"*1000
    assert serialize(m,parse_stdin(m,large))==large
    for invalid in ("1001\n"+"1 1 1\n"*1001,"1\n1 2 1","1\n1 1","1\n1 1 1 0"):
        with pytest.raises(ValueError):parse_stdin(m,invalid)
    assert any(c["t"]==1000 for c in generate(m,2026,3))
    review=review_draft(statement,m,evidence,[])
    assert not review["uncited_attributes"]
    p={"manifest":m,"intake":intake,"provenance":review["provenance"],"reference":"print(0)",
       "controls":[{"case":parse_stdin(m,x["stdin"]),"expected":x["stdout"]} for x in samples]}
    assert validate_package(resolve_semantic_review(p))
    # Never erase an explicitly stated distinctness/cross-row restriction.
    assert repeated_binary_rows_draft(statement.replace("\nOutput", " No two rows may be equal.\nOutput"),bad) is None
    generic="Input The first line contains an integer q (1 <= q <= 100). Then q lines contain four integers each, each integer is either 0 or 1. Output Print a single integer."
    other,_=repeated_binary_rows_draft(generic,bad)
    validate_manifest(other)
    assert serialize(other,parse_stdin(other,"2\n0 0 0 0\n1 1 1 1"))=="2\n0 0 0 0\n1 1 1 1\n"
    oversized={**m,"fields":[{"name":name,"kind":"word","min":1,"max":1000,"alphabet":"ab"} for name in ("word","other","third")],"lines":[["word","other","third"]]}
    with pytest.raises(ValueError,match="input size"):validate_manifest(oversized)


def test_finite_token_draft_and_all_generation_paths():
    from algoxray.v4_draft_review import repeated_token_draft, explicit_token_choices, resolve_semantic_review
    from algoxray.v4_contracts import validate_manifest, validate_case, generate, parse_stdin, serialize, smaller
    from algoxray.v4_guidance import hypothesis_cases,case_schema
    from algoxray.v4_test_plan import construct
    from algoxray.v4_preparation_structured import word_boundary_cases
    from jsonschema import Draft202012Validator
    statement=("Input\nThe first line contains a single integer n (1\u2009\u2264\u2009n\u2009\u2264\u2009150) "
               "\u2014 the number of statements in the programme.\nNext n lines contain a statement each. "
               "Each statement contains exactly one operation (++ or --) and exactly one variable x (denoted as letter \u00abX\u00bb). "
               "Thus, there are no empty statements. The operation and the variable can be written in any order.\nOutput\nPrint a single integer.")
    base={**M,"schema_version":2,"statement":statement}
    m,ev=repeated_token_draft(statement,base)
    validate_manifest(m)
    choices={"++X","X++","--X","X--"}
    assert set(m["fields"][0]["choices"])==choices and m["repeat"]=={"min":1,"max":150}
    for value in choices:
        case=parse_stdin(m,"1\n"+value)
        assert serialize(m,case)=="1\n"+value+"\n"
    for value in ("+-X","XXX","+++", "X", "X+-"):
        with pytest.raises(ValueError):parse_stdin(m,"1\n"+value)
    for c in [*generate(m,7,12),*hypothesis_cases(m,7,5),*[construct(m,7,level) for level in ("minimum","maximum","near_limits","middle","varied")]]:
        validate_case(m,c)
        Draft202012Validator(case_schema(m)).validate(c)
        assert all(row["token"] in choices for row in c["cases"])
    package={"manifest":m,"reference":"n=int(input())\nprint(sum(1 if '+' in input() else -1 for _ in range(n)))"}
    proposals=word_boundary_cases(package,7)
    assert {row["token"] for p in proposals for row in p["case"]["cases"]}==choices
    for c in smaller(m,parse_stdin(m,"4\nX--\n++X\nX++\n--X")):
        validate_case(m,c)
    r=review_draft(statement,m,ev,[])
    assert r["uncited_attributes"]==[]
    p={**package,"provenance":r["provenance"],"controls":[{"case":parse_stdin(m,"1\n++X"),"expected":"1"},{"case":parse_stdin(m,"2\nX++\n--X"),"expected":"0"}]}
    assert validate_package(resolve_semantic_review(p))
    changed=copy.deepcopy(m);changed["fields"][0]["choices"].remove("X--")
    assert review_draft(statement,changed,ev,[])["uncited_attributes"]==["token.choices"]
    assert repeated_token_draft(statement.replace("\nOutput","\nNo two statements may repeat.\nOutput"),base) is None
    # Generic domain, not a Bit++ exception.
    assert explicit_token_choices('Each command is one of "GO", "STOP", or "WAIT".')==["GO","STOP","WAIT"]
    generic={**M,"fields":[{"name":"command","kind":"word","min":2,"max":4,"choices":["GO","STOP","WAIT"]}],"lines":[["command"]]}
    validate_manifest(generic)
    from algoxray.v4_package_audit import small_cases
    assert {c["command"] for c in small_cases(generic,10)}=={"GO","STOP","WAIT"}
