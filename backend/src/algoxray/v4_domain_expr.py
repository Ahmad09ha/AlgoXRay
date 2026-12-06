"""Closed, data-only integer expressions and predicates (DE-01).

Bounds, guarantees and aggregate constraints are described as JSON data and
interpreted here. There is no eval/exec, attribute access, import or user
callable. Every expression carries a sound integer interval derived from the
declared domains of the fields it references, so a grammar can bound cost and
prove or reject constructibility before generating any input.

Expression forms (exactly one key per object, except integer literals):
  5                                  integer literal (bool is rejected)
  {"ref": "n"}                       earlier integer field
  {"len": "a"}                       length of an earlier list or word
  {"sum"|"min_of"|"max_of"|"distinct": "a"}   integer-list aggregate
  {"count": {"of": "s", "chars": "aeiou"}}     characters of s in the set
  {"count": {"of": "a", "equals": 0}}          list items equal to a literal
  {"count": {"of": "a", "mod": [2, 0]}}        list items x with x % k == r
  {"add"|"min"|"max": [e1, e2, ...]}            2..8 operands
  {"sub"|"mul": [e1, e2]}
  {"div"|"mod": [e, c]}              floor division / modulo by a literal c > 0
  {"digit_sum"|"digit_count": e}     decimal digits of a nonnegative value
  {"prefix_min"|"prefix_max": {"of": "a"}}      running sums of an integer list
  {"prefix_min"|"prefix_max"|"weighted_sum": {"of": "s", "weights": {"(": 1, ")": -1}}}
                                     running balance of a word, each character
                                     adding its weight (characters not listed add 0)
  A prefix scan ranges over the nonempty prefixes; an empty sequence scans to 0.
Predicate forms:
  {"le"|"lt"|"ge"|"gt"|"eq"|"ne": [e1, e2]}
  {"all"|"any": [p1, ...]}  (1..16)   {"not": p}
R7: an operand of a comparison may be an exact quotient {"ratio": [e1, e2]}:
the rational number e1/e2, with e2 >= 1 for every declared value. "n/k <= 10^5"
is {"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 100000]}. It is compared
exactly (never rounded) and accepted nowhere else.
"""
from dataclasses import dataclass
from fractions import Fraction
import re

MAX_ABS=10**40
MAX_DEPTH=8
MAX_NODES=64
MAX_ARGS=8
MAX_PREDICATES=16
MAX_DIVISOR=10**18
MAX_COUNT_MODULUS=10**6
MAX_LENGTH=10**7
_NAME=re.compile(r"[a-z][a-z0-9_]{0,39}\Z")
COMPARISONS=("le","lt","ge","gt","eq","ne")
_LIST_AGG=("sum","min_of","max_of","distinct")
_NAMED=("ref","len")+_LIST_AGG
_NARY=("add","min","max")
_SCAN=("prefix_min","prefix_max","weighted_sum")
MAX_WEIGHT=10**6

class ExprError(ValueError):
    """A construct is not representable exactly; it is never approximated."""

def _require(ok,message):
    if not ok:raise ExprError(message)

def _int(value):
    return type(value) is int

@dataclass(frozen=True)
class IntInfo:
    """Declared inclusive domain of an earlier integer field."""
    lo:int
    hi:int

@dataclass(frozen=True)
class ListInfo:
    """Element domain and length range of an earlier integer list."""
    lo:int
    hi:int
    len_lo:int
    len_hi:int

@dataclass(frozen=True)
class WordInfo:
    """Length range and alphabet of an earlier word."""
    len_lo:int
    len_hi:int
    alphabet:str

def _check_info(info):
    if isinstance(info,IntInfo):
        _require(_int(info.lo) and _int(info.hi) and -MAX_ABS<=info.lo<=info.hi<=MAX_ABS,"Invalid integer field domain")
    elif isinstance(info,ListInfo):
        _require(all(_int(x) for x in (info.lo,info.hi,info.len_lo,info.len_hi)),"Invalid list field domain")
        _require(-MAX_ABS<=info.lo<=info.hi<=MAX_ABS and 0<=info.len_lo<=info.len_hi<=MAX_LENGTH,"Invalid list field domain")
    elif isinstance(info,WordInfo):
        _require(_int(info.len_lo) and _int(info.len_hi) and 0<=info.len_lo<=info.len_hi<=MAX_LENGTH,"Invalid word field length")
        _require(type(info.alphabet) is str and info.alphabet and len(set(info.alphabet))==len(info.alphabet),"Invalid word alphabet")
    else:
        raise ExprError("Invalid field info")

@dataclass(frozen=True)
class Expr:
    """Compiled integer expression with a sound interval [lo, hi]."""
    op:str
    args:tuple
    lo:int
    hi:int

    def evaluate(self,scope):
        """Exact value for concrete earlier values; scope maps name -> int/list/str."""
        value=_eval(self,scope)
        _require(self.lo<=value<=self.hi,"Value outside the analysed domain; scope does not match the declared fields")
        return value

    def describe(self):
        op,a=self.op,self.args
        if op=="const":return a[0]
        if op in _NAMED:return {op:a[0]}
        if op=="count_chars":return {"count":{"of":a[0],"chars":a[1]}}
        if op=="count_eq":return {"count":{"of":a[0],"equals":a[1]}}
        if op=="count_mod":return {"count":{"of":a[0],"mod":[a[1],a[2]]}}
        if op in _SCAN:return {op:{"of":a[0]} if a[1] is None else {"of":a[0],"weights":dict(a[1])}}
        if op in _NARY or op in ("sub","mul"):return {op:[x.describe() for x in a]}
        if op=="ratio":return {op:[x.describe() for x in a]}
        if op in ("div","mod"):return {op:[a[0].describe(),a[1]]}
        return {op:a[0].describe()}

    @property
    def refs(self):
        if self.op=="const":return frozenset()
        if self.op in _NAMED or self.op in ("count_chars","count_eq","count_mod")+_SCAN:return frozenset((self.args[0],))
        return frozenset().union(*(x.refs for x in self.args if isinstance(x,Expr)))

    def affine(self):
        """(constant, ((field, coefficient), ...)) if exactly affine in integer refs, else None."""
        form=_affine(self)
        if form is None:return None
        constant,terms=form
        return constant,tuple(sorted((k,v) for k,v in terms.items() if v))

@dataclass(frozen=True)
class Pred:
    """Compiled predicate over earlier values."""
    op:str
    args:tuple

    def holds(self,scope):
        op,a=self.op,self.args
        if op in COMPARISONS:
            left,right=a[0].evaluate(scope),a[1].evaluate(scope)
            return {"le":left<=right,"lt":left<right,"ge":left>=right,"gt":left>right,"eq":left==right,"ne":left!=right}[op]
        if op=="all":return all(p.holds(scope) for p in a)
        if op=="any":return any(p.holds(scope) for p in a)
        return not a[0].holds(scope)

    def decide(self):
        """'always', 'never' or 'unknown' from intervals alone (sound, not complete)."""
        op,a=self.op,self.args
        if op in COMPARISONS:
            x,y=a
            if op in ("ge","gt"):x,y=y,x;op="le" if op=="ge" else "lt"
            if op=="le":return "always" if x.hi<=y.lo else "never" if x.lo>y.hi else "unknown"
            if op=="lt":return "always" if x.hi<y.lo else "never" if x.lo>=y.hi else "unknown"
            equal="always" if x.lo==x.hi==y.lo==y.hi else "never" if x.hi<y.lo or y.hi<x.lo else "unknown"
            if op=="eq":return equal
            return {"always":"never","never":"always"}.get(equal,"unknown")
        if op=="not":return {"always":"never","never":"always"}.get(a[0].decide(),"unknown")
        verdicts=[p.decide() for p in a]
        if op=="all":
            if "never" in verdicts:return "never"
            return "always" if all(v=="always" for v in verdicts) else "unknown"
        if "always" in verdicts:return "always"
        return "never" if all(v=="never" for v in verdicts) else "unknown"

    def describe(self):
        if self.op in COMPARISONS:return {self.op:[x.describe() for x in self.args]}
        if self.op=="not":return {"not":self.args[0].describe()}
        return {self.op:[p.describe() for p in self.args]}

    @property
    def refs(self):
        return frozenset().union(*(x.refs for x in self.args))

def _bounded(op,args,lo,hi):
    _require(-MAX_ABS<=lo and hi<=MAX_ABS,"Expression may exceed the exact integer bound")
    return Expr(op,tuple(args),lo,hi)

class _Compiler:
    def __init__(self,env):
        _require(type(env) is dict and len(env)<=4096,"Expected a field environment")
        for key,info in env.items():
            _require(type(key) is str and _NAME.fullmatch(key) is not None,"Invalid field name")
            _check_info(info)
        self.env=env;self.nodes=0

    def tick(self,depth):
        self.nodes+=1
        _require(self.nodes<=MAX_NODES,"Expression node budget exceeded")
        _require(depth<=MAX_DEPTH,"Expression nesting too deep")

    def field(self,key,kinds):
        _require(type(key) is str and _NAME.fullmatch(key) is not None,"Invalid field reference")
        info=self.env.get(key)
        _require(info is not None,"Unknown or not yet visible field: "+key)
        _require(isinstance(info,kinds),"Incompatible field type: "+key)
        return info

    def expr(self,raw,depth=0):
        self.tick(depth)
        if _int(raw):
            _require(abs(raw)<=MAX_ABS,"Constant exceeds the exact integer bound")
            return Expr("const",(raw,),raw,raw)
        _require(type(raw) is dict and len(raw)==1,"Expected exactly one expression operator")
        op,arg=next(iter(raw.items()))
        if op=="ref":
            info=self.field(arg,IntInfo);return Expr(op,(arg,),info.lo,info.hi)
        if op=="len":
            info=self.field(arg,(ListInfo,WordInfo));return Expr(op,(arg,),info.len_lo,info.len_hi)
        if op in _LIST_AGG:
            info=self.field(arg,ListInfo)
            if op=="sum":
                lo=min(info.len_lo*info.lo,info.len_hi*info.lo);hi=max(info.len_lo*info.hi,info.len_hi*info.hi)
            elif op=="distinct":
                lo=1 if info.len_lo>=1 else 0;hi=min(info.len_hi,info.hi-info.lo+1)
            else:
                _require(info.len_lo>=1,op+" requires a list that is never empty");lo,hi=info.lo,info.hi
            return _bounded(op,(arg,),lo,hi)
        if op=="count":
            _require(type(arg) is dict and set(arg) in ({"of","chars"},{"of","equals"},{"of","mod"}),"Invalid count operator")
            if "chars" in arg:
                info=self.field(arg["of"],WordInfo);chars=arg["chars"]
                _require(type(chars) is str and 1<=len(chars)<=128 and len(set(chars))==len(chars),"Invalid character set")
                allowed=set(info.alphabet);hit=allowed&set(chars)
                if not hit:lo=hi=0
                elif hit==allowed:lo,hi=info.len_lo,info.len_hi
                else:lo,hi=0,info.len_hi
                return Expr("count_chars",(arg["of"],chars),lo,hi)
            info=self.field(arg["of"],ListInfo)
            if "mod" in arg:
                pair=arg["mod"]
                _require(type(pair) is list and len(pair)==2 and all(_int(x) for x in pair) and 1<=pair[0]<=MAX_COUNT_MODULUS and 0<=pair[1]<pair[0],"Count modulus must be [k, r] with 1 <= k <= 10^6 and 0 <= r < k")
                k,rest=pair;span=info.hi-info.lo+1
                if span>=k:any_hit=True;all_hit=k==1
                else:
                    found=[(v%k)==rest for v in range(info.lo,info.hi+1)]
                    any_hit=any(found);all_hit=all(found)
                lo=info.len_lo if all_hit else 0
                hi=info.len_hi if any_hit else 0
                return Expr("count_mod",(arg["of"],k,rest),lo,hi)
            value=arg["equals"]
            _require(_int(value) and abs(value)<=MAX_ABS,"Invalid counted value")
            if not info.lo<=value<=info.hi:lo=hi=0
            elif info.lo==info.hi:lo,hi=info.len_lo,info.len_hi
            else:lo,hi=0,info.len_hi
            return Expr("count_eq",(arg["of"],value),lo,hi)
        if op in _SCAN:
            return self.scan(op,arg)
        if op in _NARY:
            _require(type(arg) is list and 2<=len(arg)<=MAX_ARGS,"Expected 2..8 operands")
            items=tuple(self.expr(x,depth+1) for x in arg)
            if op=="add":lo=sum(x.lo for x in items);hi=sum(x.hi for x in items)
            elif op=="min":lo=min(x.lo for x in items);hi=min(x.hi for x in items)
            else:lo=max(x.lo for x in items);hi=max(x.hi for x in items)
            return _bounded(op,items,lo,hi)
        if op in ("sub","mul"):
            _require(type(arg) is list and len(arg)==2,"Expected exactly two operands")
            a,b=self.expr(arg[0],depth+1),self.expr(arg[1],depth+1)
            if op=="sub":lo,hi=a.lo-b.hi,a.hi-b.lo
            else:
                corners=(a.lo*b.lo,a.lo*b.hi,a.hi*b.lo,a.hi*b.hi);lo,hi=min(corners),max(corners)
            return _bounded(op,(a,b),lo,hi)
        if op in ("div","mod"):
            _require(type(arg) is list and len(arg)==2,"Expected an expression and a literal divisor")
            a=self.expr(arg[0],depth+1);c=arg[1]
            _require(_int(c) and 1<=c<=MAX_DIVISOR,"Divisor must be a positive integer literal")
            if op=="div":lo,hi=a.lo//c,a.hi//c
            elif a.lo//c==a.hi//c:lo,hi=a.lo%c,a.hi%c
            else:lo,hi=0,c-1
            return _bounded(op,(a,c),lo,hi)
        if op in ("digit_sum","digit_count"):
            a=self.expr(arg,depth+1)
            _require(a.lo>=0,op+" requires an operand that is never negative")
            if op=="digit_count":lo,hi=len(str(a.lo)),len(str(a.hi))
            else:lo,hi=(0 if a.lo==0 else 1),9*len(str(a.hi))
            return _bounded(op,(a,),lo,hi)
        raise ExprError("Unknown expression operator: "+str(op)[:40])

    def scan(self,op,arg):
        _require(type(arg) is dict and set(arg) in ({"of"},{"of","weights"}),"Invalid "+op+" operator")
        if "weights" in arg:
            info=self.field(arg["of"],WordInfo);weights=arg["weights"]
            _require(type(weights) is dict and 1<=len(weights)<=64,"weights must map 1..64 characters to integers")
            for ch,w in weights.items():
                _require(type(ch) is str and len(ch)==1 and ch in info.alphabet,"Weighted character not in the word alphabet")
                _require(_int(w) and abs(w)<=MAX_WEIGHT,"Weights must be integers with |w| <= 10^6")
            step=[weights.get(c,0) for c in info.alphabet]
            lo,hi,len_lo,len_hi=min(step),max(step),info.len_lo,info.len_hi
            key=tuple(sorted(weights.items()))
        else:
            _require(op!="weighted_sum","weighted_sum needs weights; use sum for an integer list")
            info=self.field(arg["of"],ListInfo)
            lo,hi,len_lo,len_hi=info.lo,info.hi,info.len_lo,info.len_hi
            key=None
        empty=len_lo==0
        if op=="weighted_sum":
            low,high=min(len_lo*lo,len_hi*lo),max(len_lo*hi,len_hi*hi)
        elif len_hi==0:
            low=high=0
        elif op=="prefix_min":
            low=lo if lo>=0 else len_hi*lo;high=hi
            if empty:low,high=min(low,0),max(high,0)
        else:
            low=lo;high=hi if hi<=0 else len_hi*hi
            if empty:low,high=min(low,0),max(high,0)
        return _bounded(op,(arg["of"],key),low,high)

    def pred(self,raw,depth=0):
        self.tick(depth)
        _require(type(raw) is dict and len(raw)==1,"Expected exactly one predicate operator")
        op,arg=next(iter(raw.items()))
        if op in COMPARISONS:
            _require(type(arg) is list and len(arg)==2,"A comparison needs exactly two operands")
            return Pred(op,(self.operand(arg[0],depth+1),self.operand(arg[1],depth+1)))
        if op in ("all","any"):
            _require(type(arg) is list and 1<=len(arg)<=MAX_PREDICATES,"Expected 1..16 predicates")
            return Pred(op,tuple(self.pred(x,depth+1) for x in arg))
        if op=="not":return Pred(op,(self.pred(arg,depth+1),))
        raise ExprError("Unknown predicate operator: "+str(op)[:40])

    def operand(self,raw,depth):
        """A comparison operand: an integer expression or an exact quotient (R7)."""
        if not (type(raw) is dict and len(raw)==1 and "ratio" in raw):
            return self.expr(raw,depth)
        self.tick(depth)
        arg=raw["ratio"]
        _require(type(arg) is list and len(arg)==2,"ratio needs a numerator and a denominator")
        a,b=self.expr(arg[0],depth+1),self.expr(arg[1],depth+1)
        _require(b.lo>=1,"ratio requires a denominator that is at least 1 for every declared value")
        corners=[Fraction(x,y) for x in (a.lo,a.hi) for y in (b.lo,b.hi)]
        return _bounded("ratio",(a,b),min(corners),max(corners))

def compile_expr(raw,env):
    """Compile an integer expression against the fields visible at this point."""
    return _Compiler(env).expr(raw)

def compile_pred(raw,env):
    """Compile a predicate against the fields visible at this point."""
    return _Compiler(env).pred(raw)

def _scalar(scope,key):
    value=scope.get(key) if type(scope) is dict else None
    _require(_int(value),"Expected an integer value for "+key)
    return value

def _ints(scope,key):
    value=scope.get(key) if type(scope) is dict else None
    _require(type(value) is list and all(_int(x) for x in value),"Expected an integer list for "+key)
    return value

def _eval(e,scope):
    op,a=e.op,e.args
    if op=="const":return a[0]
    if op=="ref":return _scalar(scope,a[0])
    if op=="len":
        value=scope.get(a[0]) if type(scope) is dict else None
        _require(type(value) in (list,str),"Expected a sequence value for "+a[0])
        return len(value)
    if op in _LIST_AGG:
        value=_ints(scope,a[0])
        if op=="sum":return sum(value)
        if op=="distinct":return len(set(value))
        _require(bool(value),op+" of an empty list")
        return min(value) if op=="min_of" else max(value)
    if op=="count_chars":
        value=scope.get(a[0]) if type(scope) is dict else None
        _require(type(value) is str,"Expected a word value for "+a[0])
        chars=set(a[1]);return sum(1 for c in value if c in chars)
    if op=="count_eq":return _ints(scope,a[0]).count(a[1])
    if op=="count_mod":return sum(1 for x in _ints(scope,a[0]) if x%a[1]==a[2])
    if op in _SCAN:return scan_value(op,_steps(scope,a[0],a[1]))
    if op=="add":return sum(_eval(x,scope) for x in a)
    if op=="min":return min(_eval(x,scope) for x in a)
    if op=="max":return max(_eval(x,scope) for x in a)
    if op=="sub":return _eval(a[0],scope)-_eval(a[1],scope)
    if op=="mul":return _eval(a[0],scope)*_eval(a[1],scope)
    if op=="ratio":
        den=_eval(a[1],scope)
        _require(den>=1,"ratio with a denominator below 1")
        return Fraction(_eval(a[0],scope),den)
    if op=="div":return _eval(a[0],scope)//a[1]
    if op=="mod":return _eval(a[0],scope)%a[1]
    value=_eval(a[0],scope)
    _require(value>=0,op+" of a negative value")
    digits=str(value)
    return len(digits) if op=="digit_count" else sum(ord(c)-48 for c in digits)

def _steps(scope,key,weights):
    if weights is None:return _ints(scope,key)
    value=scope.get(key) if type(scope) is dict else None
    _require(type(value) is str,"Expected a word value for "+key)
    table=dict(weights);return [table.get(c,0) for c in value]

def scan_value(op,steps):
    """Exact value of a prefix scan over integer steps."""
    if op=="weighted_sum":return sum(steps)
    if not steps:return 0
    total=0;best=None
    for x in steps:
        total+=x
        if best is None or (total<best if op=="prefix_min" else total>best):best=total
    return best

def _affine(e):
    if e.op=="const":return e.args[0],{}
    if e.op=="ref":return 0,{e.args[0]:1}
    if e.op in ("add","sub"):
        parts=[_affine(x) for x in e.args]
        if any(p is None for p in parts):return None
        sign=[1]*len(parts) if e.op=="add" else [1,-1]
        constant=0;terms={}
        for s,(c,t) in zip(sign,parts):
            constant+=s*c
            for k,v in t.items():terms[k]=terms.get(k,0)+s*v
        return constant,terms
    if e.op=="mul":
        left,right=_affine(e.args[0]),_affine(e.args[1])
        if left is None or right is None:return None
        if left[1] and right[1]:return None
        (c,t),(k,_)=(right,left) if not left[1] else (left,right)
        return c*k,{name:v*k for name,v in t.items()}
    return None
