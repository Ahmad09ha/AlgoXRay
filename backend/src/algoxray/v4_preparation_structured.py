"""Deterministic structural proposals for arrays, matrices and repeated bodies.

All outputs are legal-input candidates; none has an expected result until the
existing reviewed oracle runs it. No algorithm classification is assumed.
"""
import ast
import random
from .v4_contracts import parse_stdin, serialize, word_value, GrammarPlan
from .v4_domain_shapes import word_extents
from .v4_spec_v2 import element_bounds, reflow_words
from .v4_test_plan import construct

def supported(package):
    m=package["manifest"]
    if type(m) is GrammarPlan:return m.has_sequences()
    return "repeat" in m or any(f["kind"] in ("ints","matrix","word","edges") for f in m["fields"])

def competing_graph_cases(package, seed, *, max_cases=2):
    """Reviewed graph-shaped packages: competing short and long routes.

    These are general directed topologies, not a claim that the problem is
    shortest path. The reviewed oracle alone determines expected results.
    """
    m=package["manifest"];meta=package.get("catalog",{})
    if type(m) is GrammarPlan:return []
    if "repeat" in m or meta.get("visualization")!="graph":return []
    name=meta.get("visual_config",{}).get("field")
    field=next((f for f in m["fields"] if f["name"]==name),None)
    if not field or field["kind"]!="matrix" or field["min"]!=0 or field["max"]!=1:return []
    results=[];seen=set()
    for level in ("maximum","middle"):
        base=construct(m,seed,level)
        n=len(base[name])
        if n<5 or any(len(row)!=n for row in base[name]):continue
        for high_short in (False,True):
            intermediate=list(range(1,n-1))
            if high_short:intermediate.reverse()
            short=intermediate[0];long=intermediate[1:]
            edges={(0,short),(short,n-1),(0,long[0]),(long[-1],n-1),*zip(long,long[1:])}
            values=[[int((i,j) in edges) for j in range(n)] for i in range(n)]
            case={**base,name:values}
            try:
                stdin=serialize(m,case)
                if parse_stdin(m,stdin)!=case or stdin in seen:continue
            except ValueError:continue
            seen.add(stdin)
            results.append({"case":case,"kind":"competing_short_and_long_routes","field":name})
            if len(results)>=max_cases:return results
    return results

def edge_topology_cases(package,seed,*,max_cases=8):
    """Exercise structurally different legal edge lists; expected outputs
    always come from the independent reviewed oracle."""
    from .v4_domain_runtime import DomainRuntime,construct as build
    from .v4_domain_graph import check_edges,count_interval
    m=package["manifest"]
    if type(m) is GrammarPlan or "repeat" in m:return []
    runtime=DomainRuntime(m);fields={f["name"]:f for f in runtime.fields}
    rng=random.Random(seed);out=[];seen=set()
    for f in runtime.edges:
        vertex=f["vertices_from"];v=fields[vertex]
        for n in dict.fromkeys([min(v["max"],max(v["min"],6)),v["min"]]):
            if not 2<=n<=10000:continue
            b=f.get("base",1);vertices=list(range(b,b+n))
            path=list(zip(vertices,vertices[1:]))
            star=[(b,i) for i in vertices[1:]]
            shapes=[("graph_path",path),("graph_star",star)]
            if n>=3:shapes.extend([("graph_cycle",path+[(vertices[-1],b)]),("graph_disconnected",path[:-1])])
            shapes.append(("graph_empty",[]))
            if n>=4:
                shapes.append(("graph_cycle_with_tail",path+[(vertices[2],b)]))
                shapes.append(("graph_reversed_path",[(v,u) for u,v in reversed(path)]))
                shapes.append(("graph_branching_tree",[(vertices[0],vertices[1]),(vertices[0],vertices[2]),*zip(vertices[2:],vertices[3:])]))
            for label,edges in shapes:
                count=len(edges);lo,hi=count_interval(f,n)
                if not lo<=count<=hi:continue
                pins={vertex:n}
                if "count_from" in f:pins[f["count_from"]]=count
                elif "count" in f and f["count"]!=count:continue
                try:
                    case=build(runtime,rng,"varied",scalar_overrides=pins)
                    weights=f.get("weights")
                    case[f["name"]]=[list(edge)+([weights["min"] if i%2==0 else weights["max"]] if weights else []) for i,edge in enumerate(edges)]
                    check_edges(f,case[f["name"]],case)
                    text=serialize(m,case)
                    if parse_stdin(m,text)!=case or text in seen:continue
                except (ValueError,TypeError,KeyError,OverflowError):continue
                seen.add(text);out.append({"case":case,"kind":label,"field":f["name"]})
                if len(out)>=max_cases:return out
    return out


def proposals(package, seed, *, max_cases=8):
    m=package["manifest"]
    if type(m) is GrammarPlan:return list(m.structured_cases(seed,max_cases))
    if not supported(package): return []
    rng=random.Random(seed)
    results=[];seen=set()
    def add(case,kind,field):
        try:
            text=serialize(m,case)
            if parse_stdin(m,text)!=case or text in seen:return
        except (ValueError,TypeError,KeyError,OverflowError):return
        seen.add(text);results.append({"case":case,"kind":kind,"field":field})
    for row in edge_topology_cases(package,seed,max_cases=max_cases):
        add(row["case"],row["kind"],row["field"])
    if len(results)>=max_cases:return results[:max_cases]
    for row in competing_graph_cases(package,seed):
        add(row["case"],row["kind"],row["field"])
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
                    if f.get("sorted") or f.get("descending"):values.sort(reverse=bool(f.get("descending")))
                    add({**c,name:values},label,name)
            elif kind=="word":
                if "choices" in f:
                    for value in f["choices"][:8]:add({**c,name:value},"finite_token_choice",name)
                    continue
                n=len(c[name]);alphabet=f["alphabet"]
                if "separator" in f:
                    sep=f["separator"];terms=alphabet.replace(sep,"")
                    add({**c,name:sep.join(terms[i%len(terms)] for i in range((n+1)//2))},"alternating_terms",name)
                    add({**c,name:sep.join([terms[-1]]*((n+1)//2))},"repeated_terms",name)
                    continue
                if n>=2 and len(alphabet)>1:
                    add({**c,name:"".join(alphabet[i%2] for i in range(n))},"alternating_symbols",name)
                    add({**c,name:alphabet[0]*(n-1)+alphabet[-1]},"single_end_symbol",name)
            elif kind=="matrix":
                n=len(c[name]);width=len(c[name][0]) if n else 0
                lo,hi=f["min"],f["max"]
                if "ones" in f:
                    # Explore corners, center and edges for a single marked cell.
                    if f["ones"]==1:
                        for i,j in dict.fromkeys(((0,0),(0,width-1),(n-1,0),(n-1,width-1),(n//2,width//2),(0,width//2),(n//2,0))):
                            add({**c,name:[[int((r,col)==(i,j)) for col in range(width)] for r in range(n)]},"marked_cell_position",name)
                    continue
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

def word_boundary_cases(package, seed, *, max_cases=4):
    """Exercise declared word lengths and neighbours of reference len comparisons.
    Constants are input hints, never correctness rules or expected outputs.
    """
    m=package["manifest"];rng=random.Random(seed)
    if type(m) is GrammarPlan:return []
    fields=[f for f in m["fields"] if f["kind"]=="word"]
    if not fields:return []
    literals=set()
    for node in ast.walk(ast.parse(package["reference"])):
        if not isinstance(node,ast.Compare):continue
        parts=[node.left,*node.comparators]
        if any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=="len" for x in parts):
            literals.update(x.value for x in parts if isinstance(x,ast.Constant) and type(x.value) is int)
    output=[];seen=set()
    def offer(case,field):
        try:
            stdin=serialize(m,case)
            if parse_stdin(m,stdin)!=case or stdin in seen:return
        except (ValueError,TypeError,KeyError,OverflowError):return
        seen.add(stdin);output.append({"case":case,"field":field,"kind":"word_length_boundary"})
    for f in fields:
        lo,hi=word_extents(f);name=f["name"]
        if "choices" in f:
            choices=f["choices"]
            if "repeat" in m:
                low,high=m["repeat"]["min"],m["repeat"]["max"]
                for offset in range(0,len(choices),high):
                    group=choices[offset:offset+high]
                    group=group+[group[-1]]*max(0,low-len(group))
                    base=construct(m,rng.getrandbits(32),"minimum")["cases"][0]
                    offer({"t":len(group),"cases":[{**base,name:word} for word in group]},name)
                    if len(output)>=max_cases:return output
            else:
                for word in choices:
                    offer({**construct(m,rng.getrandbits(32),"minimum"),name:word},name)
                    if len(output)>=max_cases:return output
            continue
        alphabet=f["alphabet"]
        sizes=list(dict.fromkeys(n for n in [*(v+d for v in sorted(literals) for d in (-1,0,1)),lo,lo+1,hi-1,hi] if lo<=n<=hi))
        sizes=sizes[:24]
        def word(n):
            return word_value(f,rng,n)
        def resized(base,n):
            by_name={x["name"]:x for x in m["fields"]}
            root=f
            while "length_from" in root:root=by_name[root["length_from"]]
            name_root=root["name"]
            if root["kind"]=="int":base={**base,name_root:n}
            elif root["kind"]=="word" and "alphabet" in root:
                base={**base,name_root:word_value(root,rng,n)}
            elif name_root!=name:return base
            base[name]=word(n)
            try:return reflow_words(m["fields"],base)
            except ValueError:return base
        if "repeat" in m:
            low,high=m["repeat"]["min"],m["repeat"]["max"]
            for offset in range(0,len(sizes),high):
                group=sizes[offset:offset+high]
                if not group:continue
                while len(group)<low:group.append(group[-1])
                base=construct(m,rng.getrandbits(32),"minimum")["cases"][0]
                offer({"t":len(group),"cases":[resized(dict(base),n) for n in group]},name)
                if len(output)>=max_cases:return output
        else:
            for n in sizes:
                base=construct(m,rng.getrandbits(32),"minimum")
                offer(resized(base,n),name)
                if len(output)>=max_cases:return output
    return output
