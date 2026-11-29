"""Original disclosed development tasks for AlgoXRay.

These authored cases are not a held-out benchmark, not user submissions,
and not approved training data. Keep hidden evaluator probes separate from
preparation controls. All program strings execute only in the pinned worker.
"""
from copy import deepcopy

def scalar(name, lo, hi):
    return {"name":name,"kind":"int","min":lo,"max":hi}

def array(name, lo, hi, length_from, **extra):
    return {"name":name,"kind":"ints","min":lo,"max":hi,"length_from":length_from,**extra}

def matrix(name, rows_from, cols_from):
    return {"name":name,"kind":"matrix","min":0,"max":1,"rows_from":rows_from,"cols_from":cols_from}

def entry(identity, family, statement, fields, lines, reference, alternative, controls, correct, defects, *, tags, patterns=None, visualization="execution", visual_config=None, relations=None, repeat=None):
    manifest={"id":identity,"title":identity.replace("_"," "),"statement":statement,
              "schema_version":2,"fields":fields,"lines":lines,"output":"tokens"}
    if relations:manifest["relations"]=relations
    if repeat:manifest["repeat"]=repeat
    meta={"version":1,"url":"","reference_language":"python",
          "reference_origin":"Original authored AlgoXRay disclosed development fixture",
          "trust_basis":"development_reference","visualization":visualization,"tags":tags}
    if visual_config:meta["visual_config"]=visual_config
    package={"manifest":manifest,"reference":reference,"reference_alt":alternative,
             "controls":[{"case":c,"expected":str(o),"origin":"independent_calculation"} for c,o in controls],
             "catalog":meta,"test_plan":{"version":1,"patterns":patterns or {}}}
    programs=[{"id":"correct","label":"correct","source":correct}]
    programs.extend({"id":name,"label":"defective","source":source,"witness":case,"expected":str(expected),
                     "fault_label":fault} for name,source,case,expected,fault in defects)
    return {"family":family,"package":package,"programs":programs,
            "split":"development_only","training_approved":False,
            "rights_basis":"Original generated development fixtures for AlgoXRay; no external source code; training and redistribution not approved by this record."}

INTERVAL_REF="""a,b,c,d=map(int,input().split())
if a<=d and c<=b:
    print(min(b,d)-max(a,c)+1)
else:
    print(0)
"""
INTERVAL_ALT="""a,b,c,d=map(int,input().split())
print(max(0,min(b,d)-max(a,c)+1))
"""
INTERVAL_CORRECT="""a,b,c,d=map(int,input().split())
print(len(set(range(a,b+1)) & set(range(c,d+1))))
"""
INTERVAL=entry("dev_interval_overlap","interval_intersection","Given inclusive integer intervals [a,b] and [c,d], print the number of common integers.",
    [scalar("a",-10,0),scalar("b",-10,10),scalar("c",-10,0),scalar("d",-10,10)],[["a","b","c","d"]],
    INTERVAL_REF,INTERVAL_ALT,[({"a":-3,"b":2,"c":-1,"d":1},3),({"a":-4,"b":-3,"c":-2,"d":4},0)],
    INTERVAL_CORRECT,[
        ("strict_touch",INTERVAL_REF.replace("a<=d and c<=b","a<d and c<b"),{"a":-5,"b":-2,"c":-2,"d":3},1,"inclusive_boundary"),
        ("missing_endpoint",INTERVAL_ALT.replace("+1))","))"),{"a":-4,"b":2,"c":-1,"d":3},4,"off_by_one")],
    tags=["math","intervals"],relations=[{"left":"a","right":"b","op":"le"},{"left":"c","right":"d","op":"le"}])

KADANE_REF="""n=int(input())
a=list(map(int,input().split()))
best=ending=a[0]
for x in a[1:]:
    ending=max(x,ending+x)
    best=max(best,ending)
print(best)
"""
KADANE_ALT="""n=int(input())
a=list(map(int,input().split()))
best=a[0]
for i in range(n):
    s=0
    for j in range(i,n):
        s+=a[j]
        best=max(best,s)
print(best)
"""
KADANE_CORRECT="""n=int(input())
a=list(map(int,input().split()))
prefix=0
low=0
best=a[0]
for x in a:
    prefix+=x
    best=max(best,prefix-low)
    low=min(low,prefix)
print(best)
"""
KADANE=entry("dev_max_segment","nonempty_max_subarray","Print the largest sum of a nonempty contiguous segment.",
    [scalar("n",1,40),array("a",-20,20,"n")],[["n"],["a"]],KADANE_REF,KADANE_ALT,
    [({"n":4,"a":[-1,4,-2,3]},5),({"n":1,"a":[-9]},-9)],KADANE_CORRECT,[
        ("zero_initial",KADANE_REF.replace("best=ending=a[0]","best=ending=0"),{"n":3,"a":[-7,-3,-5]},-3,"invalid_empty_segment"),
        ("last_element_only",KADANE_REF.replace("print(best)","print(ending)"),{"n":4,"a":[6,2,-9,-2]},8,"state_vs_global_optimum")],
    tags=["dp","arrays"],patterns={"a":["duplicate","ascending","descending"]},visualization="array",visual_config={"field":"a"})

COINS_REF="""n,target=map(int,input().split())
coins=list(map(int,input().split()))
dp=[0]+[target+1]*target
for x in range(1,target+1):
    for coin in coins:
        if coin<=x:
            dp[x]=min(dp[x],dp[x-coin]+1)
print(dp[target] if dp[target]<=target else -1)
"""
COINS_ALT="""from collections import deque
n,target=map(int,input().split())
coins=list(map(int,input().split()))
seen={0}
q=deque([(0,0)])
answer=-1
while q:
    x,d=q.popleft()
    if x==target:
        answer=d
        break
    for coin in coins:
        y=x+coin
        if y<=target and y not in seen:
            seen.add(y)
            q.append((y,d+1))
print(answer)
"""
COINS_CORRECT="""n,t=map(int,input().split())
a=list(map(int,input().split()))
best=[100000]*(t+1)
best[0]=0
for coin in a:
    for i in range(coin,t+1):
        best[i]=min(best[i],best[i-coin]+1)
print(-1 if best[t]==100000 else best[t])
"""
COINS=entry("dev_unbounded_coins","unbounded_coin_minimum","With unlimited copies of each positive coin, print the minimum number of coins to sum to target; print -1 when impossible.",
    [scalar("n",1,7),scalar("target",0,40),array("coins",1,12,"n")],[["n","target"],["coins"]],
    COINS_REF,COINS_ALT,[({"n":3,"target":6,"coins":[1,3,4]},2),({"n":2,"target":5,"coins":[2,4]},-1),({"n":1,"target":0,"coins":[7]},0)],
    COINS_CORRECT,[
        ("strict_coin",COINS_REF.replace("coin<=x","coin<x"),{"n":2,"target":8,"coins":[4,6]},2,"transition_boundary"),
        ("greedy_largest", """n,t=map(int,input().split())
a=sorted(map(int,input().split()),reverse=True)
count=0
for c in a:
    count+=t//c
    t%=c
print(count if t==0 else -1)
""",{"n":3,"target":10,"coins":[1,5,6]},2,"greedy_instead_of_dp")],
    tags=["dp","shortest path"],patterns={"coins":["duplicate","ascending","descending"]},visualization="array",visual_config={"field":"coins"})

GRAPH_REF="""from collections import deque
n=int(input())
a=[list(map(int,input().split())) for _ in range(n)]
dist=[-1]*n
dist[0]=0
q=deque([0])
while q:
    u=q.popleft()
    for v in range(n):
        if a[u][v] and dist[v]==-1:
            dist[v]=dist[u]+1
            q.append(v)
print(dist[-1])
"""
GRAPH_ALT="""n=int(input())
a=[list(map(int,input().split())) for _ in range(n)]
dist=[0]+[n+1]*(n-1)
for _ in range(n-1):
    old=dist[:]
    for u in range(n):
        for v in range(n):
            if a[u][v]:
                dist[v]=min(dist[v],old[u]+1)
print(dist[-1] if dist[-1]<=n-1 else -1)
"""
GRAPH_CORRECT="""n=int(input())
a=[list(map(int,input().split())) for _ in range(n)]
frontier={0}
seen={0}
d=0
while frontier:
    if n-1 in frontier:
        print(d)
        break
    frontier={v for u in frontier for v in range(n) if a[u][v] and v not in seen}
    seen.update(frontier)
    d+=1
else:
    print(-1)
"""
def graph(n,edges):
    a=[[0]*n for _ in range(n)]
    for u,v in edges:a[u][v]=1
    return {"n":n,"a":a}
GRAPH=entry("dev_directed_distance","directed_shortest_unweighted_path","Print the shortest directed path length from vertex 0 to n-1, or -1 if unreachable. An adjacency matrix contains 0 or 1, including possible self-loops.",
    [scalar("n",1,9),matrix("a","n","n")],[["n"],["a"]],GRAPH_REF,GRAPH_ALT,
    [(graph(1,[]),0),(graph(3,[(0,1),(1,2)]),2),(graph(2,[(1,0)]),-1)],GRAPH_CORRECT,[
        ("reverse_edges",GRAPH_REF.replace("a[u][v]","a[v][u]"),graph(4,[(0,1),(1,2),(2,3)]),3,"edge_direction"),
        ("lifo_instead_of_fifo",GRAPH_REF.replace("q.popleft()","q.pop()"),graph(5,[(0,1),(0,2),(1,4),(2,3),(3,4)]),2,"frontier_order")],
    tags=["graphs","bfs"],visualization="graph",visual_config={"field":"a","vertex_base":0,"trace":{"current":"u","distances":"dist"}})

GRID_REF="""r,c=map(int,input().split())
a=[list(map(int,input().split())) for _ in range(r)]
dp=[[0]*c for _ in range(r)]
for i in range(r):
    for j in range(c):
        if a[i][j]:
            continue
        if i==0 and j==0:
            dp[i][j]=1
        else:
            dp[i][j]=(dp[i-1][j] if i else 0)+(dp[i][j-1] if j else 0)
print(dp[-1][-1])
"""
GRID_ALT="""from functools import lru_cache
r,c=map(int,input().split())
a=[list(map(int,input().split())) for _ in range(r)]
@lru_cache(None)
def ways(i,j):
    if i>=r or j>=c or a[i][j]: return 0
    if i==r-1 and j==c-1:return 1
    return ways(i+1,j)+ways(i,j+1)
print(ways(0,0))
"""
GRID_CORRECT="""r,c=map(int,input().split())
a=[list(map(int,input().split())) for _ in range(r)]
dp=[1]+[0]*(c-1)
for row in a:
    for j in range(c):
        if row[j]:
            dp[j]=0
        elif j:
            dp[j]+=dp[j-1]
print(dp[-1])
"""
GRID=entry("dev_obstacle_grid","obstacle_grid_paths","Count paths from top-left to bottom-right moving right or down. Matrix 1 means blocked; start or finish may be blocked.",
    [scalar("r",1,8),scalar("c",1,8),matrix("a","r","c")],[["r","c"],["a"]],GRID_REF,GRID_ALT,
    [({"r":2,"c":2,"a":[[0,0],[0,0]]},2),({"r":2,"c":2,"a":[[1,0],[0,0]]},0)],GRID_CORRECT,[
        ("ignores_blocked",GRID_REF.replace("if a[i][j]:","if False:"),{"r":3,"c":3,"a":[[0,0,0],[0,1,0],[0,0,0]]},2,"obstacle_state"),
        ("drops_top_transition",GRID_REF.replace("(dp[i-1][j] if i else 0)","0"),{"r":2,"c":3,"a":[[0,0,0],[0,0,0]]},3,"missing_dp_transition")],
    tags=["dp","grid"],visualization="grid",visual_config={"field":"a"})

LOWER_REF="""n,target=map(int,input().split())
a=list(map(int,input().split()))
lo,hi=0,n
while lo<hi:
    mid=(lo+hi)//2
    if a[mid]<target:lo=mid+1
    else:hi=mid
print(lo)
"""
LOWER_ALT="""import bisect
n,t=map(int,input().split())
a=list(map(int,input().split()))
print(bisect.bisect_left(a,t))
"""
LOWER_CORRECT="""n,t=map(int,input().split())
a=list(map(int,input().split()))
print(sum(x<t for x in a))
"""
LOWER=entry("dev_lower_bound","binary_search_first_not_less","For a nondecreasing integer array, print the smallest zero-based index with value >= target, or n if none exists.",
    [scalar("n",1,60),scalar("target",-15,15),array("a",-10,10,"n",sorted=True)],[["n","target"],["a"]],
    LOWER_REF,LOWER_ALT,[({"n":4,"target":2,"a":[1,2,2,3]},1),({"n":2,"target":7,"a":[1,3]},2)],LOWER_CORRECT,[
        ("upper_instead",LOWER_REF.replace("a[mid]<target","a[mid]<=target"),{"n":5,"target":0,"a":[-1,0,0,0,1]},1,"strict_vs_inclusive"),
        ("last_index_bound",LOWER_REF.replace("lo,hi=0,n","lo,hi=0,n-1"),{"n":3,"target":10,"a":[-1,1,2]},3,"exclusive_upper_bound")],
    tags=["binary search","arrays"],patterns={"a":["ascending","duplicate"]},visualization="array",visual_config={"field":"a"})

def cases():
    return deepcopy([INTERVAL,KADANE,COINS,GRAPH,GRID,LOWER])
