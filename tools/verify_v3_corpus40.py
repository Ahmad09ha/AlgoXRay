"""Second real-source corpus: independent checks, reuse the original E2E harness."""
import sys,string,json
from pathlib import Path
import verify_v3_corpus20 as core

ADDED={
"344A":("2\n01\n01\n","1","n=int(input())\nprev=None\nans=0\nfor _ in range(n):\n    s=input()\n    ans+=s!=prev\n    prev=s\nprint(ans)\n","ans+=s!=prev","ans+=1",[("word",2,2)]),
"455A":("2\n1 2\n","2","n=int(input())\na=list(map(int,input().split()))\nf=[0]*(max(a)+1)\nfor x in a:f[x]+=x\nprev=cur=0\nfor v in f:prev,cur=cur,max(cur,prev+v)\nprint(cur)\n","max(cur,prev+v)","cur+v",[(1,100000),("ints",1,100000)]),
"580A":("2\n5 5\n","2","n=int(input())\na=list(map(int,input().split()))\nbest=cur=1\nfor x,y in zip(a,a[1:]):\n    cur=cur+1 if x<=y else 1\n    best=max(best,cur)\nprint(best)\n","x<=y","x<y",[(1,100000),("ints",1,1000000000)]),
"208A":("AWUBWUBB\n","A B","s=input()\nprint(' '.join(w for w in s.split('WUB') if w))\n","' '.join","''.join",[("word",1,200)]),
"677A":("3 5\n5 6 10\n","5","n,h=map(int,input().split())\na=list(map(int,input().split()))\nprint(n+sum(x>h for x in a))\n","x>h","x>=h",[(1,1000),(1,1000),("ints",1,2000)]),
"136A":("3\n2 3 1\n","3 1 2","n=int(input())\np=list(map(int,input().split()))\na=[0]*n\nfor i,x in enumerate(p,1):\n    a[x-1]=i\nprint(*a)\n","print(*a)","print(*p)",[(1,100),("ints",1,100)]),
"144A":("3\n1 2 3\n","3","n=int(input())\na=list(map(int,input().split()))\ni=a.index(max(a))\nj=n-1-a[::-1].index(min(a))\nprint(i+n-1-j-(i>j))\n","(i>j)","(i<j)",[(2,100),("ints",1,100)]),
"469A":("3\n1 1\n2 1 2\n","Oh, my keyboard!","n=int(input())\na=list(map(int,input().split()))[1:]\nb=list(map(int,input().split()))[1:]\nprint('I become the guy.' if len(set(a+b))==n else 'Oh, my keyboard!')\n","len(set(a+b))","len(a+b)",[(1,100),(0,100),("ints",1,100),(0,100),("ints",1,100)]),
"96A":("0000001\n","NO","s=input().strip()\nprint('YES' if '0'*7 in s or '1'*7 in s else 'NO')\n",
        "'0'*7","'0'*6",[("word",1,100)]),
"118A":("Yb\n",".b","s=input().lower()\nprint(''.join('.'+c for c in s if c not in 'aoyeui'))\n",
        "'aoyeui'","'aoeui'",[("word",1,100)]),
"160A":("2\n3 3\n","2","n=int(input())\na=sorted(map(int,input().split()),reverse=True)\ntotal=sum(a)\ns=0\nfor i,x in enumerate(a,1):\n    s+=x\n    if 2*s>total:\n        print(i)\n        break\n","2*s>total","2*s>=total",[(1,100),("ints",1,100)]),
"271A":("2013\n","2014","y=int(input())+1\nwhile len(set(str(y)))!=4:\n    y+=1\nprint(y)\n","int(input())+1","int(input())",[(1000,9000)]),
"281A":("aBC\n","ABC","s=input()\nprint(s[0].upper()+s[1:])\n","s[0].upper()+s[1:]","s.capitalize()",[("word",1,1000)]),
"467A":("1\n1 3\n","1","n=int(input())\nans=0\nfor _ in range(n):\n    p,q=map(int,input().split())\n    if q-p>=2:ans+=1\nprint(ans)\n","q-p>=2","q-p>2",[(0,100),(0,100)]),
"520A":("27\nabcdefghijklmnopqrstuvwxyzA\n","YES","n=int(input())\ns=input()\nprint('YES' if len(set(s.lower()))==26 else 'NO')\n","s.lower()","s",[(1,100),("word",1,100)]),
}
INVALID={"344A":["1\n1","1\n00","2\n01","100001\n01"],"455A":["0","2\n1","1\n100001"],"580A":["0","2\n1","1\n1000000001"],"208A":["WUB","WUBWUB","Ab","A"*201],"677A":["2 3\n1 7","1 1\n3","0 5"],"136A":["3\n1 1 2","2\n1 3"],"144A":["1\n1","2\n1 101"],"469A":["3\n2 1 1\n0","3\n1 4\n0","2\n3 1 2 3\n0"],"96A":["000","111","012"],"118A":["aoyeui","ab1"],"160A":["0","2\n1","1\n101"],"271A":["999","9001"],
         "281A":["ab1","a"*1001],"467A":["1\n2 1","0","2\n1 2"],"520A":["3\nab","2\nA1","101\n"+"a"*101]}
GAPS={
"230A":"scalar header followed by dependent repeat count; current repeat is the entire input body, not a mixed header",
"363B":"150000 list elements exceeds current limit; any minimum-window index output requires semantic checker",
"427A":"100000 events and disjoint element domain {-1} union [1,10]",
"474B":"large arrays, sum bound and dependent query upper bound from array sum",
"706B":"large array and separate repeated query block; output budget and trace limits",
}
def domain(id,raw):
 t=raw.split()
 try:
  if id=="344A":return len(t)==1+int(t[0]) and 1<=int(t[0])<=100000 and all(x in ("01","10") for x in t[1:])
  if id in ("455A","580A"):
   n=int(t[0]);cap=100000 if id=="455A" else 10**9
   return 1<=n<=100000 and len(t)==n+1 and all(1<=int(x)<=cap for x in t[1:])
  if id=="208A":return len(t)==1 and 1<=len(t[0])<=200 and all(x in string.ascii_uppercase for x in t[0]) and bool(t[0].replace("WUB",""))
  if id=="677A":
   v=list(map(int,t));n,h=v[:2]
   return 1<=n<=1000 and 1<=h<=1000 and len(v)==n+2 and all(1<=x<=2*h for x in v[2:])
  if id=="469A":
   lines=raw.splitlines()
   if len(lines)!=3:return False
   n=int(lines[0]);a=list(map(int,lines[1].split()));b=list(map(int,lines[2].split()))
   return 1<=n<=100 and all(0<=x[0]<=n and len(x)==x[0]+1 and len(set(x[1:]))==x[0] and all(1<=v<=n for v in x[1:]) for x in (a,b))
  if id in ("136A","144A"):
   v=list(map(int,t));n=v[0]
   return (1 if id=="136A" else 2)<=n<=100 and len(v)==n+1 and (sorted(v[1:])==list(range(1,n+1)) if id=="136A" else all(1<=x<=100 for x in v[1:]))
  if id=="96A":return len(t)==1 and 2<=len(t[0])<=100 and set(t[0])=={"0","1"}
  if id in ("118A","281A"):return len(t)==1 and 1<=len(t[0])<=(1000 if id=="281A" else 100) and all(x in string.ascii_letters for x in t[0]) and (id!="118A" or any(x.lower() not in "aoyeui" for x in t[0]))
  if id=="520A":return len(t)==2 and 1<=int(t[0])==len(t[1])<=100 and all(x in string.ascii_letters for x in t[1])
  if id=="271A":return len(t)==1 and 1000<=int(t[0])<=9000
  v=list(map(int,t));n=v[0]
  if not 1<=n<=100:return False
  if id=="160A":return len(v)==n+1 and all(1<=x<=100 for x in v[1:])
  if id=="467A":return len(v)==1+2*n and all(0<=p<=q<=100 for p,q in zip(v[1::2],v[2::2]))
 except (ValueError,IndexError):return False
 return False
def oracle(id,raw):
 assert domain(id,raw),(id,raw[:120])
 t=raw.split()
 if id=="344A":
  import itertools
  return str(sum(1 for _ in itertools.groupby(t[1:])))
 if id=="580A":
  start=0;best=1;v=list(map(int,t[1:]))
  for i in range(1,len(v)):
   if v[i]<v[i-1]:start=i
   best=max(best,i-start+1)
  return str(best)
 if id=="455A":
  from collections import Counter
  previous=None;take=skip=0
  for x,n in sorted(Counter(map(int,t[1:])).items()):
   total=max(take,skip)
   take=(skip if previous is not None and x==previous+1 else total)+x*n
   skip=total;previous=x
  return str(max(take,skip))
 if id=="208A":
  import re
  return re.sub(r"(?:WUB)+"," ",t[0]).strip()
 if id=="677A":
  v=list(map(int,t));return str(sum(1 if x<=v[1] else 2 for x in v[2:]))
 if id=="136A":
  v=list(map(int,t));return " ".join(str(v[1:].index(i)+1) for i in range(1,v[0]+1))
 if id=="144A":
  a=list(map(int,t[1:]));n=len(a)
  return str(min(i+n-1-j-int(i>j) for i,x in enumerate(a) for j,y in enumerate(a) if x==max(a) and y==min(a)))
 if id=="469A":
  a,b=[list(map(int,line.split()))[1:] for line in raw.splitlines()[1:]]
  return "I become the guy." if all(x in a or x in b for x in range(1,int(t[0])+1)) else "Oh, my keyboard!"
 if id=="96A":
  import itertools
  return "YES" if max(len(list(g)) for k,g in itertools.groupby(t[0]))>=7 else "NO"
 if id=="118A":return "".join("." + c.lower() for c in t[0] if c.upper() not in "AOYEUI")
 if id=="281A":return t[0][:1].upper()+t[0][1:]
 if id=="520A":return "YES" if all(c in t[1].lower() for c in string.ascii_lowercase) else "NO"
 if id=="271A":
  return str(next(y for y in range(int(t[0])+1,10000) if len({y//1000,y//100%10,y//10%10,y%10})==4))
 v=list(map(int,t))
 if id=="467A":return str(sum(1 for p,q in zip(v[1::2],v[2::2]) if p+2<=q))
 if id=="160A":
  coins=sorted(v[1:]);take=0
  while sum(coins)>0 and take<=sum(coins):
   take+=coins.pop()
  # count of taken coins; positive values ensure termination
  return str(v[0]-len(coins))
 raise KeyError(id)
def main():
 import argparse
 p=argparse.ArgumentParser()
 p.add_argument("--sources",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--image",required=True)
 p.add_argument("--parallel",type=int,default=2);p.add_argument("--only",nargs="*");p.add_argument("--retry-budget",action="store_true")
 args=p.parse_args()
 core.DATA=ADDED;core.INVALID=INVALID;core.UNSUPPORTED=set();core.domain=domain;core.oracle=oracle
 sys.argv=[sys.argv[0],"--sources",str(args.sources),"--output",str(args.output),"--image",args.image,"--parallel",str(args.parallel)]
 if args.only:sys.argv+=["--only",*args.only]
 if args.retry_budget:sys.argv.append("--retry-budget")
 core.main()
if __name__=="__main__":main()
