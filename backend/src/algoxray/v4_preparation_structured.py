"""Deterministic structural proposals for arrays, matrices and repeated bodies.

All outputs are legal-input candidates; none has an expected result until the
existing reviewed oracle runs it. No algorithm classification is assumed.
"""
from copy import deepcopy
import random
from .v4_contracts import parse_stdin, serialize
from .v4_spec_v2 import element_bounds
from .v4_test_plan import construct

def supported(package):
    m=package["manifest"]
    return "repeat" in m or any(f["kind"] in ("ints","matrix","word") for f in m["fields"])

def proposals(package, seed, *, max_cases=8):
    m=package["manifest"]
    if not supported(package): return []
    rng=random.Random(seed)
    results=[];seen=set()
    def add(case,kind,field):
        try:
            text=serialize(m,case)
            if parse_stdin(m,text)!=case or text in seen:return
        except (ValueError,TypeError,KeyError,OverflowError):return
        seen.add(text);results.append({"case":case,"kind":kind,"field":field})
    # Use a legal template at each size. Repeat bodies are deliberately mixed
    # to reveal state leaking between test cases.
    if "repeat" in m:
        for level in ("minimum","middle","maximum"):
            c=construct(m,rng.getrandbits(32),level)
            if c["t"]<2:continue
            c["cases"]=[construct(m,rng.getrandbits(32),"minimum")["cases"][0] if i%2==0 else construct(m,rng.getrandbits(32),"maximum")["cases"][0] for i in range(c["t"])]
            add(c,"mixed_repeated_cases","cases")
        return results[:max_cases]
    for level in ("middle","near_limits","maximum"):
        c=construct(m,rng.getrandbits(32),level)
        for f in m["fields"]:
            name,kind=f["name"],f["kind"]
            if kind=="ints":
                n=len(c[name]);lo,hi=element_bounds(f,c)
                if n<2 or f.get("unique"):continue
                patterns=[("alternating_extrema",[lo if i%2==0 else hi for i in range(n)]),
                          ("single_interior_peak",[hi if i==n//2 else lo for i in range(n)]),
                          ("single_end_outlier",[lo]*(n-1)+[hi]),
                          ("mixed_sign_or_midpoint",[lo if i<n//3 else hi if i>=2*n//3 else (lo+hi)//2 for i in range(n)])]
                for label,values in patterns:
                    if f.get("sorted"):values.sort()
                    add({**c,name:values},label,name)
            elif kind=="word":
                n=len(c[name]);alphabet=f["alphabet"]
                if n>=2 and len(alphabet)>1:
                    add({**c,name:"".join(alphabet[i%2] for i in range(n))},"alternating_symbols",name)
                    add({**c,name:alphabet[0]*(n-1)+alphabet[-1]},"single_end_symbol",name)
            elif kind=="matrix":
                n=len(c[name]);width=len(c[name][0]) if n else 0
                lo,hi=f["min"],f["max"]
                if n and width:
                    add({**c,name:[[lo if (i+j)%2==0 else hi for j in range(width)] for i in range(n)]},"checkerboard",name)
                # Binary square matrices: useful for adjacency and grid tasks.
                if n==width and n>=2 and lo==0 and hi==1:
                    for label,predicate in [
                        ("directed_chain",lambda i,j:j==i+1),
                        ("reverse_chain",lambda i,j:i==j+1),
                        ("directed_cycle",lambda i,j:j==(i+1)%n),
                        ("disconnected_components",lambda i,j:i!=j and (i<n//2)==(j<n//2)),
                        ("outward_star",lambda i,j:i==0 and j!=0),
                        ("inward_star",lambda i,j:j==0 and i!=0)]:
                        add({**c,name:[[int(predicate(i,j)) for j in range(n)] for i in range(n)]},label,name)
            if len(results)>=max_cases:return results[:max_cases]
    return results[:max_cases]
