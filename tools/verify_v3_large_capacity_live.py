"""Bounded real Docker transport and source-domain capacity regression."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_isolation import execute_stdio,MAX_INPUT,MAX_OUTPUT
from algoxray.problem_engine_v3 import compile_ir,source_candidate
from algoxray.v4_contracts import serialize,parse_stdin
from algoxray.v4_test_plan import construct

def main():
 p=argparse.ArgumentParser();p.add_argument("--image",required=True);p.add_argument("--sources",type=Path,required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True)
 rows=[]
 def run(label,src,raw,expected=None,status="ok"):
  t=time.monotonic();r=execute_stdio(src,raw,seconds=3.0,trace_limit=0,image=a.image)
  row={"label":label,"input_bytes":len(raw.encode()),"status":r["status"],"mode":r.get("mode"),"output_bytes":len(r.get("stdout","").encode()),"seconds":round(time.monotonic()-t,2),"cleanup":r.get("cleanup_confirmed")}
  rows.append(row);print(json.dumps(row),flush=True)
  assert r["status"]==status,(label,r.get("detail"),r.get("basis"))
  assert r.get("cleanup_confirmed") is True
  if expected is not None:assert r["stdout"].split()==expected.split(),label
  return r
 refs={
 "455A":("n=int(input())\na=list(map(int,input().split()))\nf=[0]*100002\nfor x in a:f[x]+=x\nprev=cur=0\nfor v in f:prev,cur=cur,max(cur,prev+v)\nprint(cur)\n", "10000000000"),
 "580A":("n=int(input())\na=list(map(int,input().split()))\nbest=cur=1\nfor x,y in zip(a,a[1:]):\n    cur=cur+1 if x<=y else 1\n    best=max(best,cur)\nprint(best)\n","100000")
 }
 for id,(ref,expected) in refs.items():
  d=json.loads((a.sources/(id+".json")).read_text(encoding="utf-8"))
  ir=source_candidate(d["statement"]);assert ir
  compiled=compile_ir(d["statement"],ir,d["intake"]);assert compiled["compiler"]["status"]=="draft_validated"
  m=compiled["manifest"];c=construct(m,9,"maximum");raw=serialize(m,c);assert parse_stdin(m,raw)==c
  assert c["n"]==100000
  run(id+" exact maximum reference",ref,raw,expected)
  run(id+" distinct wrong reference", "print(0)\n",raw,"0")
 d=json.loads((a.sources/"344A.json").read_text(encoding="utf-8"))
 m=compile_ir(d["statement"],source_candidate(d["statement"]),d["intake"])["manifest"]
 c={"t":100000,"cases":[{"magnet":"01" if i%2==0 else "10"} for i in range(100000)]}
 raw=serialize(m,c);assert parse_stdin(m,raw)==c
 run("344A exact maximum alternating rows","n=int(input())\nprev=None\nans=0\nfor _ in range(n):\n    s=input()\n    ans+=s!=prev\n    prev=s\nprint(ans)\n",raw,"100000")
 # Stress 150k elements and large stdout independently of the still-unimplemented
 # semantic checker/query grammar of particular problems.
 raw="150000\n"+"100 "*149999+"100\n"
 run("150000 elements","n=int(input())\na=list(map(int,input().split()))\nprint(len(a),sum(a))",raw,"150000 15000000")
 run("100000 output lines","n=int(input())\na=list(map(int,input().split()))\nprint('\\n'.join(map(str,a)))", "100000\n"+"100000 "*99999+"100000\n", "100000\n"*100000)
 run("large output cap","print('x'*1048577)",raw,status="output_limit")
 run("legacy small output cap","print('x'*8193)","1\n",status="output_limit")
 try:execute_stdio("print(0)","1"*(MAX_INPUT+1),seconds=3.0,image=a.image)
 except ValueError:pass
 else:raise AssertionError("oversized input accepted")
 (a.output/"report.json").write_text(json.dumps({"rows":rows,"max_input":MAX_INPUT,"max_output":MAX_OUTPUT,"scope":"real worker transport/source-boundary tests, not full preparation or publication"},indent=2),encoding="utf-8")
if __name__=="__main__":main()
