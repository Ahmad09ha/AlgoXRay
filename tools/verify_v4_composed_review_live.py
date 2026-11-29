"""Verify source-evidence projection on the four private composed fixtures.

The exact source mappings below are development fixtures, not recognition
rules, owner approval, or published packages. Model mappings are advisory.
"""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from verify_v4_composed_lifecycle_live import package_for
from verify_v4_composed_grammar_live import SPECS
from algoxray.v4_composed_review import claims_for,review_package,source_excerpts,propose_evidence
from algoxray.v4_domain_grammar import GrammarPlan
from algoxray.v4_provider import OllamaProvider,ProviderError
from algoxray.v4_contracts import digest

def fixture_mappings(id,claims,excerpts):
    items=[]
    input_excerpts=[e["quote"] for e in excerpts if e["section"]=="input"]
    output=next(e["quote"] for e in excerpts if e["section"]=="output")
    for c in claims:
        path=c["path"]
        if c["section"]=="output":quotes=[output]
        else:
            step=int(path.split("/")[2])
            if id=="230A":quotes=[input_excerpts[0]]
            elif id=="427A":quotes=[input_excerpts[0 if step==0 or c["kind"] in ("line_layout","list_length") else 1]]
            else:quotes=[input_excerpts[step]]
            if id=="474B" and step==3 and path.endswith("/ranges/0/1"):
                # The numeric maximum is derived from the earlier sum
                # ceiling; cite both clauses and retain semantic review.
                quotes.append(input_excerpts[1])
        items.extend({"path":path,"quote":q} for q in quotes)
    return items

def main():
    p=argparse.ArgumentParser();p.add_argument("--sources",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--model",action="store_true");a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);rows=[]
    for id in SPECS:
        t=time.monotonic();d=json.loads((a.sources/(id+".json")).read_text(encoding="utf-8"))
        package=package_for(id,d);m=package["manifest"]
        plan=GrammarPlan.compile(m["grammar"])
        claims=claims_for(plan,m["output"]);excerpts=source_excerpts(m["statement"])
        evidence=fixture_mappings(id,claims,excerpts)
        report=review_package(package,evidence)
        assert report["package_sha256"]==digest(package)
        assert report["requires_semantic_review"] is True and report["public_admission"] is False
        assert all(x["status"]=="input_roundtrip_only" for x in report["samples"])
        exact=0
        for row in report["claims"]:
            for q in row["quotations"]:
                assert q["start"] is not None and m["statement"][q["start"]:q["end"]]==q["quote"]
                exact+=1
        result={"id":id,"claims":len(claims),"exact_quotes":exact,"missing_evidence":report["missing_evidence"],
                "sample_inputs_matched":len(report["samples"]),"semantic_review_pending":True,"model":None}
        (a.output/(id+"-fixture-review.json")).write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding="utf-8")
        if a.model:
            try:
                candidate=propose_evidence(OllamaProvider(timeout=70),m["statement"],m["grammar"],m["output"],samples=package["intake"]["samples"])
                assert candidate["public_admission"] is False and candidate["requires_semantic_review"] is True
                model={"status":"returned","matched_claims":len(candidate["claims"])-len(candidate["missing_evidence"]),
                       "missing_claims":len(candidate["missing_evidence"])}
                (a.output/(id+"-model-review.json")).write_text(json.dumps(candidate,indent=2,ensure_ascii=True),encoding="utf-8")
            except (ProviderError,ValueError) as exc:
                model={"status":"unavailable","reason":str(exc)[:240]}
            result["model"]=model
        result["seconds"]=round(time.monotonic()-t,2);rows.append(result)
        print(json.dumps(result),flush=True)
        (a.output/"report.json").write_text(json.dumps({"scope":"Private source review; no owner approval, public admission or output verification from quotes","rows":rows},indent=2),encoding="utf-8")
if __name__=="__main__":main()
