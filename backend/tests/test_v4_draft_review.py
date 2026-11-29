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
