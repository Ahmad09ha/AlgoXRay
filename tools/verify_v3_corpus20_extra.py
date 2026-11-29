"""Representative live checks of the dedicated repair/array/growth engines."""
import json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from verify_v3_corpus20 import DATA,oracle
from algoxray.problem_engine_v3 import source_candidate,compile_ir
from algoxray.v4_contracts import parse_stdin,serialize,validate_package
from algoxray.v4_draft_review import resolve_semantic_review
from algoxray.v4_catalog_diagrams import input_diagram
from algoxray.v4_repair import verify_repair
from algoxray.v4_observation import benchmark_source
image="sha256:92a069b7123eb1a8878e5942cc20a6b0500aef3fde03bc20f6b45e8ff33ea107"
os.environ["ALGOXRAY_V4_IMAGE"]=image
d=json.loads((ROOT/"results/intake-regression/158A.json").read_text(encoding="utf-8"))
draft=compile_ir(d["statement"],source_candidate(d["statement"]),d["intake"])
m=draft["manifest"];raw,expected,source,old,new,_=DATA["158A"]
case=parse_stdin(m,raw)
controls=[{"case":parse_stdin(m,s["stdin"]),"expected":s["stdout"].strip(),"origin":"published"} for s in d["intake"]["samples"]]
pkg=resolve_semantic_review({"manifest":m,"reference":source,"controls":controls,"intake":d["intake"],"provenance":draft["provenance"],"catalog":{"version":1,"url":d["source_url"],"reference_language":"python","reference_origin":"Private benchmark reference","trust_basis":"development_reference","visualization":"array","visual_config":{"field":"a"}},"test_plan":{"version":1,"patterns":{}}})
validate_package(pkg)
diagram=input_diagram(pkg,{"case":case})
assert diagram=={"kind":"array","values":[0]*4,"size":4}
repair=verify_repair(pkg,source.replace(old,new,1),source,case,count=1)
print("repair",repair["status"],flush=True)
points=[]
for n in (1,25,50):
 c={"n":n,"k":n,"a":[100]*n}
 points.append({"case":c,"stdin":serialize(m,c),"size":n})
bench=benchmark_source(source,points,repeats=3,package=pkg,size_field="n",total_seconds=60)
print("growth",bench["growth"],"points",len(bench["points"]),flush=True)
assert len(bench["points"])==3 and all(p["correctness"]=="recorded_match" for p in bench["points"])
out=ROOT/"results/corpus20-extra.json"
out.write_text(json.dumps({"repair":repair,"diagram":diagram,"benchmark":bench},ensure_ascii=False,indent=2),encoding="utf-8")
