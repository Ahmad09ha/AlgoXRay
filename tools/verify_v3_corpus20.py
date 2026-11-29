"""20 real-source development regression with actual Qwen, Docker, and independent controls.

No catalog mutations. Explicit gaps block downstream stages; results are not a
held-out benchmark or a guarantee of general correctness.
"""
import argparse,copy,difflib,json,os,sys,time,threading
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.problem_engine_v3 import understand,CompileError,source_candidate,compile_ir
from algoxray.v4_provider import OllamaProvider
from algoxray.v4_contracts import parse_stdin,serialize,validate_package,generate,smaller
from algoxray.v4_draft_review import resolve_semantic_review
from algoxray.v4_test_plan import construct
from algoxray.v4_preparation import prepare,PreparationLimits,validate_artifact
from algoxray.v4_catalog import student_analysis
from algoxray.v4_engine import analyze_package
from algoxray.v4_observation import benchmark_source
from algoxray.learning_hints import tutor

# Independently specified witness, expected output, reference, single injected
# student error, valid-domain shape. None of these is sent to the draft model.
DATA={
"110A":("7777777\n","YES","n=input().strip()\nc=n.count('4')+n.count('7')\nprint('YES' if c in (4,7) else 'NO')\n","c in (4,7)","c==4",[("word",1,19)]),
"116A":("3\n0 1\n1 1\n1 0\n","1","n=int(input())\ncur=peak=0\nfor _ in range(n):\n    a,b=map(int,input().split())\n    cur=cur-a+b\n    peak=max(peak,cur)\nprint(peak)\n","cur-a+b","cur+b",[(0,1000),(0,1000)]),
"263A":("1 0 0 0 0\n"+"0 0 0 0 0\n"*4,"4","for i in range(5):\n    a=list(map(int,input().split()))\n    if 1 in a:\n        print(abs(i-2)+abs(a.index(1)-2))\n",
        "abs(i-2)","abs(i-1)",[("matrix",0,1)]),
"339A":("3+2+1\n","1+2+3","s=input().strip()\nprint('+'.join(sorted(s.split('+'))))\n",
        "sorted(s.split('+'))","s.split('+')",[("word",1,100)]),
"112A":("a\nA\n","0","a=input().lower()\nb=input().lower()\nprint((a>b)-(a<b))\n",
        "b=input().lower()","b=input()",[("word",1,100)]*2),
"266A":("3\nRGG\n","1","n=int(input())\ns=input().strip()\nprint(sum(s[i]==s[i-1] for i in range(1,n)))\n",
        "range(1,n)","range(1,n-1)",[(1,50),("word",1,50)]),
"1A":("4 4 2\n","4","n,m,a=map(int,input().split())\nprint(((n+a-1)//a)*((m+a-1)//a))\n",
       "((n+a-1)//a)*((m+a-1)//a)","(n//a+1)*(m//a+1)",[(1,10**9)]*3),
"4A":("2\n","NO","w=int(input())\nprint('YES' if w%2==0 and w>2 else 'NO')\n",
       "w>2","w>=2",[(1,100)]),
"50A":("3 3\n","4","m,n=map(int,input().split())\nprint(m*n//2)\n","m*n//2","(m//2)*n",[(1,16)]*2),
"71A":("1\nabcdefghij\n","abcdefghij","t=int(input())\nfor _ in range(t):\n    s=input().strip()\n    print(s if len(s)<=10 else s[0]+str(len(s)-2)+s[-1])\n",
       "len(s)<=10","len(s)<10",[("word",1,100)]),
"158A":("4 2\n0 0 0 0\n","0","n,k=map(int,input().split())\na=list(map(int,input().split()))\nprint(sum(x>=a[k-1] and x>0 for x in a))\n",
       "x>0","x>=0",[(1,50),(1,50),("ints",0,100)]),
"231A":("1\n1 1 0\n","1","n=int(input())\nans=0\nfor _ in range(n):\n    ans+=sum(map(int,input().split()))>=2\nprint(ans)\n",
        ">=2",">2",[(0,1)]*3),
"236A":("aa\n","IGNORE HIM!","s=input().strip()\nprint('CHAT WITH HER!' if len(set(s))%2==0 else 'IGNORE HIM!')\n",
        "len(set(s))","len(s)",[("word",1,100)]),
"282A":("1\n++X\n","1","t=int(input())\nans=0\nfor _ in range(t):\n    s=input().strip()\n    if s[1]=='+':\n        ans+=1\n    else:\n        ans-=1\nprint(ans)\n",
       "ans=0","ans=1",[("word",3,3)]),
"41A":("ab\nba\n","YES","s=input().strip()\nt=input().strip()\nprint('YES' if s==t[::-1] else 'NO')\n",
       "t[::-1]","t",[("word",1,100)]*2),
"546A":("3 0 2\n","9","k,n,w=map(int,input().split())\nprint(max(0,k*w*(w+1)//2-n))\n",
        "k*w*(w+1)//2","k*w",[(1,1000),(0,10**9),(1,1000)]),
"59A":("aA\n","aa","s=input().strip()\nprint(s.upper() if sum(c.isupper() for c in s)>len(s)/2 else s.lower())\n",
       ">len(s)/2",">=len(s)/2",[("word",1,100)]),
"617A":("1\n","1","x=int(input())\nprint((x+4)//5)\n","(x+4)//5","x//5",[(1,10**6)]),
"791A":("4 4\n","1","a,b=map(int,input().split())\ny=0\nwhile a<=b:\n    a*=3\n    b*=2\n    y+=1\nprint(y)\n",
        "a<=b","a<b",[(1,10)]*2),
"977A":("10 1\n","1","n,k=map(int,input().split())\nfor _ in range(k):\n    n=n-1 if n%10 else n//10\nprint(n)\n",
        "if n%10 else","if n%10==0 else",[(2,10**9),(1,50)]),
}
UNSUPPORTED=set()
# Independent domain and oracle for all accepted test inputs, not just examples.
def domain(id,raw):
    t=raw.split()
    try:
        if id in ("71A","231A","282A"):
            n=int(t[0]);limit={"71A":100,"231A":1000,"282A":150}[id]
            if not 1<=n<=limit:return False
            if id=="71A":return len(t)==n+1 and all(1<=len(x)<=100 and x.isascii() and x.islower() and x.isalpha() for x in t[1:])
            if id=="282A":return len(t)==n+1 and all(x in ("++X","X++","--X","X--") for x in t[1:])
            return len(t)==1+n*3 and all(x in ("0","1") for x in t[1:])
        if id=="110A":return len(t)==1 and t[0].isascii() and t[0].isdigit() and t[0]==str(int(t[0])) and 1<=int(t[0])<=10**18
        if id=="116A":
            n=int(t[0]);v=list(map(int,t[1:]))
            if not 2<=n<=1000 or len(v)!=2*n or not all(0<=x<=1000 for x in v):return False
            balance=0
            for a,b in zip(v[::2],v[1::2]):
                if a>balance:return False
                balance+=b-a
            return balance==0 and v[-1]==0
        if id=="263A":
            rows=raw.splitlines()
            return len(rows)==5 and all(len(x.split())==5 for x in rows) and all(x in ("0","1") for x in t) and t.count("1")==1
        if id=="339A":
            return len(t)==1 and 1<=len(t[0])<=100 and all(x in ("1","2","3") for x in t[0].split("+"))
        if id=="112A":return len(t)==2 and 1<=len(t[0])==len(t[1])<=100 and all(x.isascii() and x.isalpha() for x in t)
        if id=="266A":
            n=int(t[0]);return len(t)==2 and 1<=n<=50 and len(t[1])==n and all(x in "RGB" for x in t[1])
        if id in ("236A","59A","41A"):
            return len(t)==(2 if id=="41A" else 1) and all(1<=len(x)<=100 and x.isascii() and x.isalpha() and (id=="59A" or x.islower()) for x in t)
        if id=="158A":
            n,k=map(int,t[:2]);a=list(map(int,t[2:]))
            return 1<=k<=n<=50 and len(a)==n and all(0<=x<=100 for x in a) and a==sorted(a,reverse=True)
        bounds=DATA[id][-1];v=list(map(int,t))
        legal=len(v)==len(bounds) and all(lo<=x<=hi for x,(lo,hi) in zip(v,bounds)) and (id not in ("50A","791A") or v[0]<=v[1])
        if legal and id=="977A":
            n,k=v
            for _ in range(k):n=n-1 if n%10 else n//10
            return n>0
        return legal
    except (ValueError,IndexError,TypeError):return False

def oracle(id,raw):
    assert domain(id,raw),(id,raw[:150])
    t=raw.split()
    if id=="110A":
        count=sum(c in "47" for c in t[0])
        return "YES" if count>0 and all(c in "47" for c in str(count)) else "NO"
    if id=="116A":
        import itertools
        v=list(map(int,t[1:]))
        return str(max(itertools.accumulate(b-a for a,b in zip(v[::2],v[1::2]))))
    if id=="263A":
        row,col=divmod(t.index("1"),5);return str(max(row-2,2-row)+max(col-2,2-col))
    if id=="339A":
        return "+".join(x for x in ("1","2","3") for _ in range(t[0].count(x)))
    if id=="112A":
        a,b=t[0].casefold(),t[1].casefold()
        return "0" if a==b else "-1" if a<b else "1"
    if id=="266A":return str(sum(x==y for x,y in zip(t[1],t[1][1:])))
    if id=="71A":return "\n".join(x if len(x)<11 else "{}{}{}".format(x[0],len(x[1:-1]),x[-1]) for x in t[1:])
    if id=="231A":return str(sum(1 for i in range(1,len(t),3) if t[i:i+3].count("1") in (2,3)))
    if id=="282A":return str(sum(1 if "+" in x else -1 for x in t[1:]))
    if id=="236A":return ("IGNORE HIM!","CHAT WITH HER!")[len(set(t[0]))%2==0]
    if id=="41A":return "YES" if list(reversed(t[0]))==list(t[1]) else "NO"
    if id=="59A":return t[0].lower() if sum(x.islower() for x in t[0])>=sum(x.isupper() for x in t[0]) else t[0].upper()
    v=list(map(int,t))
    if id=="1A":
        n,m,a=v;q,r=divmod(n,a);p,s=divmod(m,a)
        return str((q+bool(r))*(p+bool(s)))
    if id=="4A":return "YES" if any(v[0]-i>0 and (v[0]-i)%2==0 for i in range(2,v[0],2)) else "NO"
    if id=="50A":return str((v[0]*v[1]-(v[0]%2)*(v[1]%2))//2)
    if id=="158A":return str(len([x for x in v[2:] if x!=0 and x>=v[v[1]+1]]))
    if id=="546A":return str(max(0,sum(v[0]*i for i in range(1,v[2]+1))-v[1]))
    if id=="617A":
        q,r=divmod(v[0],5);return str(q+bool(r))
    if id=="791A":return str(next(y for y in range(30) if v[0]*3**y>v[1]*2**y))
    if id=="977A":
        n,k=v
        for _ in range(k):
            s=str(n)
            n=int(s[:-1] or "0") if s.endswith("0") else n-1
        return str(n)
    raise KeyError(id)

INVALID={"110A":["0","-1","01","1000000000000000001","9999999999999999999","1e18"],"116A":["1\n0 0","2\n1 0\n0 1","2\n0 2\n1 0","2\n0 1\n1 1","2\n0 1001\n1001 0"],"263A":["0 0 0 0 0\n"*5,"1 1 0 0 0\n"+"0 0 0 0 0\n"*4],"339A":["1++2","1+","12","4","+1"],"112A":["a\nbb","a1\nbb"],"266A":["3\nRG","2\nRX","51\n"+"R"*51],"1A":["0 2 1","1000000001 2 1"],"4A":["0","101"],"50A":["3 2","1 17"],
 "71A":["1\nABC","2\na"],"158A":["2 3\n100 0","2 1\n0 100","2 1\n101 0"],
 "231A":["1\n0 1 2","2\n1 1 0"],"236A":["A","a1"],"282A":["1\n+-X","1\nXXX"],
 "41A":["a\nB","a1\nb"],"546A":["0 0 2","1 1000000001 1"],"59A":["a1","+"],
 "617A":["0","1000001"],"791A":["4 3","1 11"],"977A":["1 1","2 51","2 2","1000000000 10","10 2"]}

MODEL_LOCK=threading.Lock()
class SerialModel:
    model="qwen2.5-coder:7b"
    def propose(self,task,data,schema):
        with MODEL_LOCK:return OllamaProvider().propose(task,data,schema)
WRITE_LOCK=threading.Lock()
def save(out,id,row):
    with WRITE_LOCK:
        (out/(id+".json")).write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding="utf-8")
        print(id,row.get("stage"),row.get("status"),str(row.get("error","")).encode("ascii","backslashreplace").decode(),flush=True)

def run_case(path,out,image,source_review=False):
    id=path.stem;start=time.monotonic()
    d=json.loads(path.read_text(encoding="utf-8"))
    r={"id":id,"stage":"intake","status":"running","samples":len(d["intake"]["samples"])}
    def step(name,**kwargs):
        r.update(stage=name,**kwargs);save(out,id,r)
    try:
        step("authoring")
        try:
            if source_review:
                # Test exact source-derived grammar independently of a model
                # false-negative review. No approval, publication, or research
                # independence claim; AI still participates in preparation.
                if id not in ("110A","116A","977A"):raise ValueError("Source-review mode restricted to the explicit state/decimal regression fixtures")
                ir=source_candidate(d["statement"])
                if not ir:raise ValueError("No exact source-derived candidate")
                draft=compile_ir(d["statement"],ir,d["intake"])
                draft["compiler"]["history"]=[{"stage":"explicit_source_review_test","status":draft["compiler"]["status"]}]
                r["authoring_mode"]="explicit_source_review_test_not_automatic_model_review"
            else:
                draft=understand(d["statement"],d["intake"],SerialModel(),attempts=2,wall_seconds=110)
                r["authoring_mode"]="automatic_model_review"
        except CompileError as exc:
            r.update(status="unsupported" if id in UNSUPPORTED and exc.code=="unsupported_structure" else "authoring_failed",
                     error=exc.code+": "+str(exc));return r
        r["draft"]={"status":draft["compiler"]["status"],"history":draft["compiler"]["history"],
                    "blockers":draft["compiler"]["blockers"]}
        if id in UNSUPPORTED:
            r.update(status="unsafe_acceptance",error="Known unrepresentable source constraint was not blocked");return r
        if draft["compiler"]["status"]!="draft_validated":
            r.update(status="draft_needs_review",error=str(draft["compiler"]["blockers"])[:250]);return r
        m=draft["manifest"];witness,expected,reference,old,new,shape=DATA[id]
        assert oracle(id,witness)==expected,"Independent witness mismatch"
        # Probe the actual declared ranges, not merely sample agreement.
        fields=m["fields"]
        shape_actual=[(f["min"],f["max"]) if f["kind"]=="int" else (f["kind"],f["min"],f["max"]) for f in fields]
        assert shape_actual==shape,("Wrong declared domain",shape_actual,shape)
        assert m["output"]=="tokens",("Unexpected output policy",m["output"])
        if id in ("50A","791A"):assert m.get("relations")==[{"left":fields[0]["name"],"right":fields[1]["name"],"op":"le"}]
        if id=="158A":
            assert fields[2].get("descending") is True and not fields[2].get("sorted") and not fields[2].get("unique")
            assert m.get("relations")==[{"left":fields[0]["name"],"right":fields[1]["name"],"op":"ge"}]
        if id in ("71A","231A","282A"):assert m["repeat"]=={"min":1,"max":{"71A":100,"231A":1000,"282A":150}[id]}
        if id=="263A":assert fields[0]["ones"]==1 and fields[0]["rows"]==fields[0]["cols"]==5
        if id=="339A":assert fields[0]["separator"]=="+" and set(fields[0]["alphabet"])==set("123+")
        if id=="110A":assert fields[0]["decimal_min"]=="1" and fields[0]["decimal_max"]=="1000000000000000000"
        if id=="116A":assert [f["flow_role"] for f in fields]==["out","in"] and draft["manifest"]["repeat"]=={"min":2,"max":1000}
        if id=="977A":assert fields[1]["positive_steps_from"]==fields[0]["name"]
        if id in ("112A","266A"):assert fields[1]["length_from"]==fields[0]["name"]
        if id=="344A":assert m["repeat"]=={"min":1,"max":100000} and set(fields[0]["choices"])=={"01","10"}
        if id=="282A":assert set(fields[0]["choices"])=={"++X","--X","X++","X--"}
        assert all(domain(id,serialize(m,c)) for c in generate(m,2026,12))
        assert all(domain(id,serialize(m,construct(m,17,l))) for l in ("minimum","maximum","near_limits","middle","varied"))
        assert all(domain(id,serialize(m,c)) for c in smaller(m,parse_stdin(m,witness)))
        for raw in INVALID[id]:
            try:parse_stdin(m,raw)
            except ValueError:pass
            else:raise AssertionError("Accepted illegal input "+raw)
        controls=[];seen=set()
        for raw,output,origin in [(witness,expected,"independent_calculation")]+[(x["stdin"],x["stdout"],"published") for x in d["intake"]["samples"]]:
            c=parse_stdin(m,raw);identity=serialize(m,c)
            assert oracle(id,identity).split()==output.split(),("Sample differs from independent oracle",raw)
            if identity not in seen:controls.append({"case":c,"expected":output.strip(),"origin":origin});seen.add(identity)
        # Test-only synthetic review after explicit independent checks above.
        pkg=resolve_semantic_review({"manifest":m,"reference":reference,"controls":controls,"intake":d["intake"],"provenance":draft["provenance"],
            "catalog":{"version":1,"url":d["source_url"],"reference_language":"python","reference_origin":"Private regression reference authored for this test; no accepted-submission claim","trust_basis":"development_reference","visualization":"execution"},
            "test_plan":{"version":1,"patterns":{}}})
        validate_package(pkg)
        step("grammar_validated",grammar={"generated":17,"negative":len(INVALID[id]),"controls":len(controls),"independent_source_checks":True})
        limits=(PreparationLimits(wall_seconds=240,worker_calls=80,cases=12,mutants=3,model_steps=3,matrix_calls=56)
                if os.environ.get("ALGOXRAY_CORPUS_RETRY_BUDGET")=="1" else
                PreparationLimits(wall_seconds=160,worker_calls=36,cases=8,mutants=2,model_steps=1,matrix_calls=28))
        r["preparation_budget"]={"wall_seconds":limits.wall_seconds,"worker_calls":limits.worker_calls,"cases":limits.cases,"mutants":limits.mutants,"model_steps":limits.model_steps,"matrix_calls":limits.matrix_calls}
        step("preparing")
        a=prepare(pkg,limits=limits,image=image,provider=SerialModel())
        validate_artifact(pkg,a,image,allow_partial=True)
        for test in a["tests"]:
            assert domain(id,test["stdin"]),"Generated illegal input"
            assert oracle(id,test["stdin"]).split()==test["expected"].split(),"Oracle mismatch"
        # Retain exact test-only bundles so future regression/pilot reviews can
        # inspect them. A smoke bundle is NOT an owner-approved catalog edition.
        bundle_dir=out/"bundles";bundle_dir.mkdir(exist_ok=True)
        (bundle_dir/(id+".json")).write_text(json.dumps({"scope":"development_smoke_not_publication",
            "package":pkg,"artifact":a},ensure_ascii=False,indent=2),encoding="utf-8")
        r["development_bundle"]=str(bundle_dir/(id+".json"))
        q=a["quality"]
        step("prepared",preparation={"status":a["status"],"stop":a["stop_reason"],"tests":len(a["tests"]),"invalid":q["invalid"],"duplicates":q["duplicate"],
            "levels":q["coverage_levels"],"finite":q["finite_body_coverage"],"model_successes":q["model_successes"],"model_errors":q["model_errors"],
            "matrix_resolved":q["resolved_pairs"],"matrix_possible":q["possible_pairs"],"mutants":q["confirmed_wrong_answer_mutants"],
            "relations":q["relation_observations"],"knowledge_records":q["knowledge_records"],"worker_calls":len(a["workers"])})
        if a["status"]!="completed":
            r.update(status="preparation_incomplete",error=a["stop_reason"]);return r
        wrong=reference.replace(old,new,1)
        assert wrong!=reference
        fault_line=next(i+1 for i,(x,y) in enumerate(zip(reference.splitlines(),wrong.splitlines())) if x!=y)
        def check(source,case=None,prepared=None):
            return student_analysis(pkg,analyze_package(pkg,source,case=case,count=1,reduce_calls=0,
                generator="catalog",capture_example=True,session_seconds=70,prepared=prepared,prepared_suite="extended"))
        step("student_wrong")
        result=check(wrong,prepared=a)
        assert result["status"]=="observed_mismatch",result["status"]
        w=result["witness"];trace=w.get("trace",{})
        r["student_wrong"]={"status":result["status"],"fault_line":fault_line,"trace_events":len(trace.get("events",[])),
                           "profile":bool(trace.get("profile")),"flow":bool(result.get("observed_flow")),
                           "trace_tables":bool(result.get("trace_tables")),"visualization":result.get("visualization")}
        failing_case=parse_stdin(m,w["stdin"])
        step("hints")
        hints=tutor(result,SerialModel(),lambda candidate:check(candidate,case=failing_case))
        r["hints"]={"status":hints["status"],"levels":len(hints["learning_hints"]),"fault_line_reached":any(h.get("line")==fault_line for h in hints["learning_hints"]),
            "verified_fix_at_fault":any(h.get("line")==fault_line and h.get("authority")=="witness_verified" for h in hints["learning_hints"]),
            "experiments":hints.get("experiments",[])}
        step("student_correct")
        correct=check(reference,prepared=a)
        r["student_correct"]={"status":correct["status"],"search":correct.get("search",{})}
        assert correct["status"]=="no_witness_found",correct["status"]
        step("benchmark")
        bench=benchmark_source(reference,[{"case":failing_case,"stdin":serialize(m,failing_case),"size":len(w["stdin"].split())}],repeats=2,package=pkg,total_seconds=45)
        r["performance"]={"stop":bench["stop_reason"],"points":len(bench["points"]),"correctness":[x["correctness"] for x in bench["points"]],
            "measured_runs":sum(len(x["runs"]) for x in bench["points"]),"growth":bench["growth"]["status"]}
        assert bench["stop_reason"]=="completed" and all(x["correctness"]=="recorded_match" for x in bench["points"])
        r["status"]="smoke_passed"
    except Exception as exc:
        r.update(status="failed",error=type(exc).__name__+": "+str(exc)[:400])
    finally:
        r["seconds"]=round(time.monotonic()-start,2)
        save(out,id,r)
    return r

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sources",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--image",required=True)
    p.add_argument("--parallel",type=int,default=2)
    p.add_argument("--only",nargs="*")
    p.add_argument("--retry-budget",action="store_true",help="Use a larger bounded preparation budget; report separately from the default smoke.")
    p.add_argument("--source-review-test",action="store_true",help="Separate exact-source development test; not automatic authoring or approval")
    args=p.parse_args();os.environ["ALGOXRAY_V4_IMAGE"]=args.image
    os.environ["ALGOXRAY_CORPUS_RETRY_BUDGET"]="1" if args.retry_budget else "0"
    args.output.mkdir(parents=True,exist_ok=True)
    paths=[x for x in args.sources.glob("*.json") if x.stem in set(DATA)|UNSUPPORTED and (not args.only or x.stem in args.only)]
    paths.sort(key=lambda p:(p.stem!="158A",p.stem not in UNSUPPORTED,p.stem))
    assert len(paths)==len(args.only or (set(DATA)|UNSUPPORTED)),[x.stem for x in paths]
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        futures=[pool.submit(run_case,path,args.output,args.image,args.source_review_test) for path in paths]
        for future in as_completed(futures):future.result()
    rows=[json.loads((args.output/(p.stem+".json")).read_text(encoding="utf-8")) for p in paths]
    report={"scope":"Explicit exact-source development test, not automated model review" if args.source_review_test else "Private development smoke, reduced per-case budgets; blocked domains never execute","rows":rows}
    (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("FINAL",[(r["id"],r["status"],r["stage"]) for r in rows],flush=True)

if __name__=="__main__":main()
