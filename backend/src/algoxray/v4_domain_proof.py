"""Conservative integer constructibility proofs for declarative domains.

Difference constraints x-y<=k close over earlier scalar fields. A field is
admitted only if every legal prefix can be extended; generation never
changes a source's declared bounds or relies on reject-and-retry. Nonlinear
constraints are intentionally over-approximated by their declared ranges.
A failed proof is an unsupported domain, not evidence of unsatisfiability.
"""
from dataclasses import dataclass
from math import inf

@dataclass(frozen=True)
class Affine:
    constant:int=0
    terms:tuple=()

def literal(x):return Affine(x)
def variable(name,coefficient=1,constant=0):return Affine(constant,((name,coefficient),))

class PrefixProof:
    def __init__(self):
        self.names=[None]  # constant-zero anchor
        self.index={}
        self.edges=[]
        self.dist=[[0]]

    def add(self,f,incoming):
        """Only call after proving the next scalar interval is nonempty."""
        name=f["name"];i=len(self.names)
        self.names.append(name);self.index[name]=i
        self.edges.extend(((0,i,f["max"]),(i,0,-f["min"])))
        for r in incoming:
            # R7: left + offset op right; "ne" removes single values only (see scalar).
            j=self.index[r["left"]];op=r["op"];c=r.get("offset",0)
            if op in ("le","lt","eq"):self.edges.append((i,j,-int(op=="lt")-c))
            if op in ("ge","gt","eq"):self.edges.append((j,i,-int(op=="gt")+c))
        n=len(self.names);d=[[inf]*n for _ in range(n)]
        for j in range(n):d[j][j]=0
        for a,b,k in self.edges:d[a][b]=min(d[a][b],k)
        for k in range(n):
            for a in range(n):
                for b in range(n):
                    d[a][b]=min(d[a][b],d[a][k]+d[k][b])
        if any(d[j][j]<0 for j in range(n)):raise ValueError("Inconsistent scalar relations")
        self.dist=d

    def upper_bound(self,*signed):
        """Sound upper bound of a sum of signed affine expressions.

        Start with independent intervals; replace pairs of positive and
        negative units by their proved difference bound. Correlated pairs
        improve the bound without claiming an exact general linear solver.
        For a single difference this is exact over the linear prefix model.
        """
        terms={};result=0
        for sign,expr in signed:
            result+=sign*expr.constant
            for name,k in expr.terms:terms[name]=terms.get(name,0)+sign*k
        pos={self.index[name]:k for name,k in terms.items() if k>0}
        neg={self.index[name]:-k for name,k in terms.items() if k<0}
        d=self.dist
        result+=sum(k*d[0][i] for i,k in pos.items())+sum(k*d[i][0] for i,k in neg.items())
        pairs=sorted(((d[0][i]+d[j][0]-d[j][i],i,j) for i in pos for j in neg),reverse=True)
        for saving,i,j in pairs:
            count=min(pos[i],neg[j])
            if count and saving>0:
                result-=count*saving;pos[i]-=count;neg[j]-=count
        return result

    def prove_interval(self,lowers,uppers,message):
        if any(self.upper_bound((1,lo),(-1,hi))>0 for lo in lowers for hi in uppers):
            raise ValueError(message)

    def scalar(self,f,incoming):
        lower=[literal(f["min"])];upper=[literal(f["max"])]
        for r in incoming:
            name=r["left"];op=r["op"];c=r.get("offset",0)
            if op in ("le","lt","eq"):lower.append(variable(name,constant=int(op=="lt")+c))
            if op in ("ge","gt","eq"):upper.append(variable(name,constant=-int(op=="gt")+c))
        self.prove_interval(lower,upper,"Relations do not guarantee a constructible interval; revise bounds")
        # R7: k "ne" relations each forbid one value, so the interval needs k+1 values.
        k=sum(1 for r in incoming if r["op"]=="ne")
        if k and any(self.upper_bound((1,lo),(-1,hi))>-k for lo in lower for hi in upper):
            raise ValueError("Distinct values cannot be guaranteed: the interval may hold too few values")
        self.add(f,incoming)

    def integer_list(self,f):
        lower=[literal(f["min"])];upper=[literal(f["max"])]
        if "min_from" in f:lower.append(variable(f["min_from"]))
        if "max_from" in f:upper.append(variable(f["max_from"],f.get("max_from_factor",1)))
        self.prove_interval(lower,upper,"Element bounds do not guarantee a constructible interval")
        if "allowed" in f:
            from .v4_value_sets import prove_allowed
            prove_allowed(self,f,lower,upper)
        if f.get("unique"):
            size=literal(f["length"]) if "length" in f else variable(f["length_from"])
            if any(self.upper_bound((1,lo),(1,size),(-1,hi))>1 for lo in lower for hi in upper):
                raise ValueError("Unique list length exceeds available values or constructibility cannot be proven")

def prove_constructible(fields,relations):
    """Common admission proof for scalar intervals and list cardinality."""
    proof=PrefixProof()
    incoming={f["name"]:[] for f in fields}
    for r in relations:incoming[r["right"]].append(r)
    by_name={f["name"]:f for f in fields}
    for f in fields:
        if f["kind"]=="int":proof.scalar(f,incoming[f["name"]])
        elif f["kind"]=="ints":proof.integer_list(f)
        elif f["kind"]=="word" and "subsequence_of" in f:
            # R7: a subsequence is never longer than its source word.
            from .v4_value_sets import prove_subsequence
            prove_subsequence(proof,f,by_name[f["subsequence_of"]])
        # R6: every record column is a list of values bounded like an integer list.
        elif f["kind"]=="records":
            # R7: column flags are proved per block (prove_order) with the block's row count.
            for column in f["columns"]:proof.integer_list({k:v for k,v in column.items() if k not in ("sorted","descending","unique")})
            from .v4_records import prove_order
            prove_order(proof,f)
    return proof

def _closure(fields,relations,declared):
    """Shortest-path closure of the difference constraints over the integer scalars:
    (index, d) with x_b - x_a <= d[index[a]][index[b]] and node 0 the constant zero."""
    names=[f["name"] for f in fields if f["kind"]=="int"]
    index={name:i+1 for i,name in enumerate(names)};n=len(names)+1
    d=[[inf]*n for _ in range(n)]
    for i in range(n):d[i][i]=0
    def edge(a,b,k):d[a][b]=min(d[a][b],k)
    for f in fields:
        if f["kind"]=="int":
            i=index[f["name"]];edge(0,i,f.get("declared_max",f["max"]) if declared else f["max"]);edge(i,0,-f["min"])
    for r in relations:
        if r["left"] not in index or r["right"] not in index or r["op"]=="ne":continue
        i,j=index[r["right"]],index[r["left"]];op=r["op"];c=r.get("offset",0)
        if op in ("le","lt","eq"):edge(i,j,-int(op=="lt")-c)
        if op in ("ge","gt","eq"):edge(j,i,-int(op=="gt")+c)
    for k in range(n):
        for a in range(n):
            for b in range(n):
                if d[a][k]+d[k][b]<d[a][b]:d[a][b]=d[a][k]+d[k][b]
    if any(d[i][i]<0 for i in range(n)):raise ValueError("Inconsistent scalar relations")
    return index,d

def tight_scalar_bounds(fields,relations,declared=True):
    """R7: {name: (lo, hi)} of every integer scalar over ALL its relations (earlier and later).

    The difference constraints (left + offset op right, "ne" ignored) close over the
    scalars; a value outside the closed interval has no legal completion. With
    declared=True the statement's limits (declared_max) are used, else the generation caps.
    Raises ValueError when no assignment satisfies the relations at all.
    """
    index,d=_closure(fields,relations,declared)
    return {name:(-d[i][0],d[0][i]) for name,i in index.items()}

def generation_plan(fields,relations):
    """R7: what generation must add so that every prefix it draws can be completed.

    "1 <= a, b <= 1000, a > b": a = 1 is declared but has no legal b. The closure of the
    difference constraints (scalars and the columns of one row of a block with row
    relations) gives every implied relation between an earlier and a later value
    ("1 <= x < y <= n" implies x <= n-1); drawing each value within its closed interval
    given the values drawn before it never reaches a dead end. The manifest keeps its
    declared bounds and relations and validation stays exact; only the constructor uses
    the plan. Returns {} when the prefix proof already holds (every manifest admitted
    before R7), else {"bounds": {name: (lo, hi)}, "relations": [scalar relations],
    "rows": {block: [row relations]}}. Raises ValueError when the plan cannot be proved.
    """
    try:
        prove_constructible(fields,relations);return {}
    except (ValueError,KeyError) as exc:
        first=exc
    # Checker 6: facts are derived through a block only when it always has a row; a block that may
    # be empty ("1 <= x < y <= n" with q >= 0) must not narrow n for every input.
    by_name={f["name"]:f for f in fields}
    blocks=[f for f in fields if f["kind"]=="records" and f.get("relations")
            and by_name.get(f["count_from"],{}).get("min",0)+f.get("count_offset",0)>=1]
    if not relations and not blocks:raise first
    order=[];pseudo=[]
    for f in fields:
        if f["kind"]=="int":order.append(f["name"]);pseudo.append(f)
        elif f in blocks:
            for c in f["columns"]:
                order.append(c["name"]);pseudo.append({"name":c["name"],"kind":"int","min":c["min"],"max":c["max"]})
    links=[r for f in blocks for c in f["columns"] for r in
           ([{"left":c["min_from"],"right":c["name"],"op":"le"}] if "min_from" in c else [])
           +([{"left":c["max_from"],"right":c["name"],"op":"ge"}] if "max_from" in c else [])]+[r for f in blocks for r in f["relations"]]
    try:index,d=_closure(pseudo,list(relations)+links,False)
    except ValueError:raise first from None
    bounds={name:(-d[i][0],d[0][i]) for name,i in index.items()}
    column_of={c["name"]:f["name"] for f in blocks for c in f["columns"]}
    implied=[]
    for k,q in enumerate(order):
        for p in order[:k]:
            # A later scalar is never bounded by one row's column; columns of other blocks are unrelated.
            if p in column_of and (q not in column_of or column_of[p]!=column_of[q]):continue
            up,down=d[index[p]][index[q]],d[index[q]][index[p]]
            if up<inf:implied.append({"left":p,"right":q,"op":"ge",**({"offset":up} if up else {})})
            if down<inf:implied.append({"left":p,"right":q,"op":"le",**({"offset":-down} if down else {})})
    scalar_extra=[r for r in implied if r["right"] not in column_of]
    rows={f["name"]:[r for r in implied if column_of.get(r["right"])==f["name"]] for f in blocks}
    out=[]
    for f in fields:
        if f in blocks:
            cols=[{**c,"min":bounds[c["name"]][0],"max":bounds[c["name"]][1]} for c in f["columns"]]
            out.append({**f,"columns":cols,"relations":f["relations"]+rows[f["name"]]})
        elif f["kind"]=="int":out.append({**f,"min":bounds[f["name"]][0],"max":bounds[f["name"]][1]})
        else:out.append(f)
    try:prove_constructible(out,list(relations)+scalar_extra)
    except (ValueError,KeyError):raise first from None
    changed={name:b for name,b in bounds.items() if b!=next((x["min"],x["max"]) for x in pseudo if x["name"]==name)}
    return {"bounds":changed,"relations":scalar_extra,"rows":rows}

def generation_bounds(fields,relations):
    """R7: admission check of generation_plan (raises when not constructible); the plan."""
    return generation_plan([f for f in fields if f["kind"]!="edges"],relations)

def implied_bound(manifest,field,attr,literal):
    """R7: the tight min or max of scalar `field` when its declared `attr` is `literal`
    (the value a quotation states), given the manifest's relations; None if unknown."""
    relations=manifest.get("relations") or []
    fields=[f for f in manifest.get("fields",[]) if type(f) is dict and f.get("kind")=="int"]
    if not relations or not any(f["name"]==field for f in fields) or attr not in ("min","max"):return None
    trial=[{**f,attr:literal} if f["name"]==field else f for f in fields]
    trial=[{k:v for k,v in f.items() if not (k=="declared_max" and attr=="max" and f["name"]==field)} for f in trial]
    try:tight=tight_scalar_bounds(trial,[r for r in relations if type(r) is dict])
    except (ValueError,KeyError,TypeError):return None
    return tight[field][0 if attr=="min" else 1]
