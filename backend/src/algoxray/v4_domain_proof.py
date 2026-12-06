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
            j=self.index[r["left"]];op=r["op"]
            if op in ("le","lt","eq"):self.edges.append((i,j,-int(op=="lt")))
            if op in ("ge","gt","eq"):self.edges.append((j,i,-int(op=="gt")))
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
            name=r["left"];op=r["op"]
            if op in ("le","lt","eq"):lower.append(variable(name,constant=int(op=="lt")))
            if op in ("ge","gt","eq"):upper.append(variable(name,constant=-int(op=="gt")))
        self.prove_interval(lower,upper,"Relations do not guarantee a constructible interval; revise bounds")
        self.add(f,incoming)

    def integer_list(self,f):
        lower=[literal(f["min"])];upper=[literal(f["max"])]
        if "min_from" in f:lower.append(variable(f["min_from"]))
        if "max_from" in f:upper.append(variable(f["max_from"],f.get("max_from_factor",1)))
        self.prove_interval(lower,upper,"Element bounds do not guarantee a constructible interval")
        if f.get("unique"):
            size=literal(f["length"]) if "length" in f else variable(f["length_from"])
            if any(self.upper_bound((1,lo),(1,size),(-1,hi))>1 for lo in lower for hi in upper):
                raise ValueError("Unique list length exceeds available values or constructibility cannot be proven")

def prove_constructible(fields,relations):
    """Common admission proof for scalar intervals and list cardinality."""
    proof=PrefixProof()
    incoming={f["name"]:[] for f in fields}
    for r in relations:incoming[r["right"]].append(r)
    for f in fields:
        if f["kind"]=="int":proof.scalar(f,incoming[f["name"]])
        elif f["kind"]=="ints":proof.integer_list(f)
        # R6: every record column is a list of values bounded like an integer list.
        elif f["kind"]=="records":
            for column in f["columns"]:proof.integer_list(column)
    return proof
