"""Independent, source-reviewed CE-02a development benchmark.

Uses internal grammar only, never catalog publication or automatic source
recognition. Fixture references are authored here, not Accepted submissions.
"""
import argparse,bisect,itertools,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_domain_grammar import GrammarPlan,LEVELS
from algoxray.v4_isolation import execute_stdio
from algoxray.v4_contracts import digest

def i(name,lo,hi,**kw):return {"name":name,"ranges":[[lo,hi]],**kw}
def line(*fs):return {"line":list(fs)}
def rep(name,count,*body):return {"repeat":{"name":name,"count":{"ref":count},"body":list(body)}}
SPECS={
 "230A":{"steps":[line(i("s",1,10000),i("n",1,1000)),rep("dragons","n",line(i("x",1,10000),i("y",0,10000)))]},
 "427A":{"steps":[line(i("n",1,100000)),line({"name":"events","ranges":[[-1,-1],[1,10]],"length":{"ref":"n"}})]},
 "474B":{"steps":[line(i("n",1,100000)),line(i("a",1,1000,length={"ref":"n"},sum_max=1000000)),line(i("m",1,100000)),line(i("q",1,1000000,length={"ref":"m"},upper={"sum":"a"}))]},
 "706B":{"steps":[line(i("n",1,100000)),line(i("x",1,100000,length={"ref":"n"})),line(i("q",1,100000)),rep("days","q",line(i("m",1,10**9)))]},
}
REFERENCE={
 "230A":"s,n=map(int,input().split())\na=sorted(tuple(map(int,input().split())) for _ in range(n))\nfor x,y in a:\n    if s<=x:\n        print('NO');break\n    s+=y\nelse:print('YES')\n",
 "427A":"n=int(input())\np=bad=0\nfor v in map(int,input().split()):\n    if v>0:p+=v\n    elif p:p-=1\n    else:bad+=1\nprint(bad)\n",
 "474B":"from itertools import accumulate\nfrom bisect import bisect_left\nn=int(input())\na=list(accumulate(map(int,input().split())))\nm=int(input())\nprint('\\n'.join(str(bisect_left(a,x)+1) for x in map(int,input().split())))\n",
 "706B":"from bisect import bisect_right\nn=int(input())\na=sorted(map(int,input().split()))\nq=int(input())\nprint('\\n'.join(str(bisect_right(a,int(input()))) for _ in range(q)))\n",
}
def independent(id,raw):
 t=list(map(int,raw.split()));n=t[0]
 if id=="230A":
  s,n=t[:2];assert 1<=s<=10000 and 1<=n<=1000 and len(t)==2*n+2
  pairs=list(zip(t[2::2],t[3::2]));assert all(1<=x<=10000 and 0<=y<=10000 for x,y in pairs)
  # Different ordering method: weakest-first by original order among ties.
  for index in sorted(range(n),key=lambda j:pairs[j][0]):
   x,y=pairs[index]
   if s<=x:return "NO"
   s+=y
  return "YES"
 if id=="427A":
  assert 1<=n<=100000 and len(t)==n+1 and all(v==-1 or 1<=v<=10 for v in t[1:])
  prefix=itertools.accumulate(t[1:]);return str(-min(0,*prefix))
 assert 1<=n<=100000
 a=t[1:n+1];assert len(a)==n
 q=t[n+1];values=t[n+2:]
 assert 1<=q<=100000 and len(values)==q
 if id=="474B":
  assert all(1<=v<=1000 for v in a) and sum(a)<=1000000
  assert all(1<=v<=sum(a) for v in values) if len(a)<=10 else min(values)>=1 and max(values)<=sum(a)
  # Sweep queries in sorted order, with independent cumulative walking.
  answers=[0]*q;j=0;right=a[0]
  for pos in sorted(range(q),key=values.__getitem__):
   while right<values[pos]:j+=1;right+=a[j]
   answers[pos]=j+1
 else:
  assert all(1<=v<=100000 for v in a) and all(1<=v<=10**9 for v in values)
  counts=[0]*100001
  for v in a:counts[v]+=1
  cumulative=list(itertools.accumulate(counts))
  answers=[cumulative[min(v,100000)] for v in values]
 return "\n".join(map(str,answers))

INVALID={
 "230A":["1 0\n","10001 1\n1 0\n","1 2\n1 0\n","1 1\n1 -1\n"],
 "427A":["1\n0\n","1\n-2\n","1\n11\n","2\n1\n"],
 "474B":["1\n1\n1\n2\n","2\n1001 1\n1\n1\n","1001\n"+"1000 "*1001+"\n1\n1\n","1\n1\n2\n1\n"],
 "706B":["1\n0\n1\n1\n","1\n1\n1\n0\n","1\n1\n2\n1\n","1\n1\n1\n1000000001\n"],
}
def main():
 p=argparse.ArgumentParser();p.add_argument("--sources",type=Path,required=True);p.add_argument("--image",required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True);rows=[]
 for id,spec in SPECS.items():
  start=time.monotonic()
  d=json.loads((a.sources/(id+".json")).read_text(encoding="utf-8"))
  plan=GrammarPlan.compile(spec)
  # Source captures are input to independent operator-authored fixtures,
  # not interpreted or modified by the grammar compiler.
  statement=d["statement"]
  cases=[]
  for level in LEVELS:
   c=plan.construct(2026,level);raw=plan.serialize(c)
   assert plan.parse(raw)==c;expected=independent(id,raw)
   if level in ("minimum","maximum"):assert plan.extent_matches(c,level)
   cases.append((level,raw,expected))
  for seed in range(3):
   c=plan.construct(seed,"varied");raw=plan.serialize(c);assert plan.parse(raw)==c
   independent(id,raw)
  for raw in INVALID[id]:
   try:plan.parse(raw)
   except ValueError:pass
   else:raise AssertionError((id,"invalid admitted"))
  small=plan.construct(2026,"minimum")
  for c in plan.smaller(plan.construct(2026,"middle"),limit=2):
   raw=plan.serialize(c);assert plan.parse(raw)==c;independent(id,raw)
  # The actual source capture stores samples; inspect its samples when
  # available, and never infer missing source outputs.
  samples=d.get("samples") or d.get("intake",{}).get("samples") or []
  sample_count=0
  for sample in samples:
   if "stdin" not in sample or "stdout" not in sample:continue
   raw=sample["stdin"];plan.parse(raw)
   expected=independent(id,raw);assert expected.split()==sample["stdout"].split(),(id,"sample")
   sample_count+=1
  result={"id":id,"source_sha":digest(statement),"capacity":plan.capacity,"legal_levels":len(cases),"additional_varied":3,"invalid_rejected":len(INVALID[id]),"source_samples_verified":sample_count,"docker":[]}
  for level,raw,expected in cases:
   if level not in ("minimum","maximum","varied"):continue
   r=execute_stdio(REFERENCE[id],raw,seconds=3.0,trace_limit=0,image=a.image)
   assert r["status"]=="ok" and r.get("cleanup_confirmed") is True,(id,level,r.get("status"),r.get("detail"))
   assert r["stdout"].split()==expected.split(),(id,level)
   result["docker"].append({"level":level,"input_bytes":len(raw.encode()),"output_bytes":len(r["stdout"].encode()),"status":"matched_independent_oracle"})
  result["seconds"]=round(time.monotonic()-start,2);rows.append(result)
  print(json.dumps(result),flush=True)
  (a.output/"report.json").write_text(json.dumps({"scope":"Internal source-reviewed composed grammar, not product authoring, publication or Accepted provenance","rows":rows},indent=2),encoding="utf-8")
if __name__=="__main__":main()
