"""Internal, closed compositional integer input grammar (CE-02a).

No public schema or package admission is implied. The compiler accepts data
only: ordered lines and scoped repeats, integer interval unions, counted
lists, earlier scalar/sum references, and nonnegative list sum ceilings.
Every prefix must be constructible and the worst-case wire/object cost
must fit the existing worker budget. No arbitrary predicates or eval.
"""
from dataclasses import dataclass
from copy import deepcopy
import random,re
from .v4_domain_codec import LineReader,integers,format_tokens,MAX_INTEGER
from .v4_isolation import MAX_INPUT

MAX_ITEMS=250000
MAX_RECORDS=150000
MAX_LIST=150000
MAX_INT=MAX_INTEGER
MAX_DEPTH=6
MAX_NODES=128
_NAME=re.compile(r"[a-z][a-z0-9_]{0,39}\Z")
LEVELS=("minimum","maximum","near_limits","middle","varied")

def require(ok,message):
    if not ok:raise ValueError(message)

def int_value(value):
    return type(value) is int

def name(value):
    require(type(value) is str and _NAME.fullmatch(value),"Invalid field name")
    return value

@dataclass(frozen=True)
class IntervalSet:
    intervals:tuple
    @classmethod
    def compile(cls,raw):
        require(type(raw) is list and 1<=len(raw)<=16,"Expected 1..16 integer intervals")
        pairs=[]
        for row in raw:
            require(type(row) is list and len(row)==2 and all(int_value(x) for x in row),"Invalid integer interval")
            lo,hi=row
            require(-MAX_INT<=lo<=hi<=MAX_INT and (not pairs or pairs[-1][1]+1<lo),"Intervals must be bounded, ordered and disjoint")
            pairs.append((lo,hi))
        return cls(tuple(pairs))
    @property
    def lo(self):return self.intervals[0][0]
    @property
    def hi(self):return self.intervals[-1][1]
    @property
    def size(self):return sum(hi-lo+1 for lo,hi in self.intervals)
    def contains(self,v):
        if not int_value(v):return False
        if len(self.intervals)==1:return self.lo<=v<=self.hi
        return any(lo<=v<=hi for lo,hi in self.intervals)
    def cap(self,hi):
        if hi>=self.hi:return self
        result=tuple((a,min(b,hi)) for a,b in self.intervals if a<=hi)
        require(bool(result),"Empty dependent integer domain")
        return IntervalSet(result)
    def at(self,rank):
        for lo,hi in self.intervals:
            size=hi-lo+1
            if rank<size:return lo+rank
            rank-=size
        raise ValueError("Invalid interval rank")
    def pick(self,level,rng):
        n=self.size
        if level=="minimum":rank=0
        elif level=="maximum":rank=n-1
        elif level=="middle":rank=(n-1)//2
        elif level=="near_limits":rank=rng.choice((min(1,n-1),max(0,n-2)))
        else:rank=rng.randrange(n)
        return self.at(rank)

@dataclass(frozen=True)
class Summary:
    kind:str
    lo:int
    hi:int

@dataclass(frozen=True)
class Ref:
    field:str
    op:str
    def resolve(self,scope):
        return scope[self.field][1 if self.op=="sum" else 0]

@dataclass(frozen=True)
class Field:
    name:str
    domain:IntervalSet
    length:Ref|int|None=None
    upper:Ref|None=None
    sum_max:int|None=None
    min_count:int|None=None
    max_count:int|None=None
    def extent(self,scope):
        return self.domain.cap(self.upper.resolve(scope)) if self.upper else self.domain
    def count(self,scope):
        return self.length.resolve(scope) if isinstance(self.length,Ref) else self.length

@dataclass(frozen=True)
class Line:
    fields:tuple

@dataclass(frozen=True)
class Repeat:
    name:str
    count:Ref
    body:object
    min_count:int
    max_count:int

@dataclass(frozen=True)
class Record:
    nodes:tuple
    names:tuple
    wire_bytes:int
    items:int
    records:int

def _ref(raw,visible,*,scalar_only=False):
    require(type(raw) is dict and set(raw) in ({"ref"},{"sum"}),"Expected an earlier field reference")
    op,field=next(iter(raw.items()));name(field)
    summary=visible.get(field)
    require(summary is not None and summary.kind==("list" if op=="sum" else "int") and (not scalar_only or op=="ref"),"Reference must resolve to an earlier compatible field")
    return Ref(field,op),summary

class _Compiler:
    def __init__(self):self.nodes=0
    def tick(self):
        self.nodes+=1;require(self.nodes<=MAX_NODES,"Grammar node budget exceeded")
    def record(self,raw,outer,depth=0):
        require(depth<=MAX_DEPTH and type(raw) is list and 1<=len(raw)<=MAX_NODES,"Invalid record or grammar depth")
        visible=dict(outer);names=[];nodes=[];wire=items=records=0
        for step in raw:
            self.tick()
            require(type(step) is dict and set(step) in ({"line"},{"repeat"}),"Unknown grammar node")
            if "line" in step:
                line=step["line"];require(type(line) is list and 1<=len(line)<=32,"Invalid line")
                fields=[];wire+=1
                for f in line:
                    self.tick()
                    require(type(f) is dict and {"name","ranges"}<=set(f)<={"name","ranges","length","upper","sum_max"},"Unknown field attribute")
                    key=name(f["name"]);require(key not in visible,"Duplicate or shadowed field")
                    domain=IntervalSet.compile(f["ranges"]);upper=None;effective_hi=domain.hi
                    if "upper" in f:
                        upper,summary=_ref(f["upper"],visible)
                        require(summary.lo>=domain.lo,"Dependent upper bound cannot be proved constructible")
                        effective_hi=domain.cap(summary.hi).hi
                    length=None;sum_max=None;low=high=None
                    if "length" in f:
                        val=f["length"]
                        if int_value(val):length=val;low=high=val
                        else:length,summary=_ref(val,visible,scalar_only=True);low,high=summary.lo,summary.hi
                        require(0<=low<=high<=MAX_LIST,"List length exceeds capacity")
                        lower_sum=low*domain.lo if domain.lo>=0 else high*domain.lo
                        upper_sum=high*effective_hi if effective_hi>=0 else low*effective_hi
                        if "sum_max" in f:
                            sum_max=f["sum_max"]
                            require(int_value(sum_max) and domain.lo>=0 and high*domain.lo<=sum_max<=MAX_INT,"List sum ceiling cannot be proved constructible")
                            upper_sum=min(upper_sum,sum_max)
                        visible[key]=Summary("list",lower_sum,upper_sum)
                        count=high
                    else:
                        require("sum_max" not in f,"Sum ceiling requires a list")
                        visible[key]=Summary("int",domain.lo,effective_hi);count=1
                    fields.append(Field(key,domain,length,upper,sum_max,low,high));names.append(key)
                    width=max(len(str(domain.lo)),len(str(effective_hi)))+1
                    wire+=width*count;items+=count
                nodes.append(Line(tuple(fields)))
            else:
                rep=step["repeat"]
                require(type(rep) is dict and set(rep)=={"name","count","body"},"Invalid repeat")
                key=name(rep["name"]);require(key not in visible,"Duplicate or shadowed field")
                count,summary=_ref(rep["count"],visible,scalar_only=True)
                require(0<=summary.lo<=summary.hi<=MAX_RECORDS,"Repeat count exceeds capacity")
                body=self.record(rep["body"],visible,depth+1)
                nodes.append(Repeat(key,count,body,summary.lo,summary.hi));names.append(key)
                visible[key]=Summary("record",0,0)
                wire+=body.wire_bytes*summary.hi
                items+=body.items*summary.hi
                records+=(body.records+1)*summary.hi
            require(wire<=MAX_INPUT and items<=MAX_ITEMS and records<=MAX_RECORDS,"Grammar exceeds input byte/item/record budget")
        return Record(tuple(nodes),tuple(names),wire,items,records)

class _BoundaryMismatch(Exception):pass

@dataclass(frozen=True)
class GrammarPlan:
    """Immutable compiled plan. Shape traversal serves parse/build/check/encode.

    A scope stores each earlier value and its precomputed aggregate. Repeated
    bodies get a lexical child scope; siblings never leak their local values.
    """
    root:Record
    @classmethod
    def compile(cls,spec):
        require(type(spec) is dict and set(spec)=={"steps"},"Expected composed grammar steps")
        return cls(_Compiler().record(spec["steps"],{}))

    @property
    def capacity(self):
        return {"bytes":self.root.wire_bytes,"items":self.root.items,"records":self.root.records}

    def _walk(self,record,scope,mode,*,reader=None,values=None,choose=None,lines=None):
        context=dict(scope);out={}
        if mode in ("check","encode"):
            require(type(values) is dict and set(values)==set(record.names),"Wrong record fields")
        if mode=="repair" and type(values) is not dict:values={}
        for node in record.nodes:
            if isinstance(node,Repeat):
                count=node.count.resolve(context)
                if mode in ("check","encode"):
                    old=values[node.name];require(type(old) is list and len(old)==count,"Wrong repeat count: "+node.name)
                elif mode=="repair":
                    old=values.get(node.name,[]);old=old if type(old) is list else []
                else:old=[]
                if mode in ("check","encode"):
                    for row in old:self._walk(node.body,context,mode,reader=reader,values=row,choose=choose,lines=lines)
                    out[node.name]=old
                else:
                    out[node.name]=[self._walk(node.body,context,mode,reader=reader,values=old[i] if i<len(old) else None,choose=choose,lines=lines) for i in range(count)]
                continue
            tokens=reader.read_row() if mode=="parse" else None
            cursor=0;encoded=[]
            for f in node.fields:
                domain=f.extent(context);count=f.count(context)
                amount=1 if count is None else count
                if mode=="parse":
                    require(cursor+amount<=len(tokens),"Wrong number of input tokens: "+f.name)
                    raw=integers(tokens[cursor:cursor+amount]);cursor+=amount
                    source=raw[0] if count is None else raw
                elif mode in ("check","encode"):source=values[f.name]
                elif mode=="repair":source=values.get(f.name)
                else:source=None
                if count is None:
                    if mode=="build":value=choose(domain)
                    elif mode=="repair":value=source if domain.contains(source) else domain.lo
                    else:value=source
                    require(domain.contains(value),"Illegal "+f.name)
                    if mode=="check" and choose is not None and value!=choose(domain):raise _BoundaryMismatch
                    aggregate=None
                    if mode=="encode":encoded.append(value)
                else:
                    if mode in ("check","encode","parse"):
                        require(type(source) is list and len(source)==count,"Wrong list length: "+f.name)
                    elif mode=="repair" and type(source) is not list:source=[]
                    if mode in ("check","encode","parse"):
                        # Validate the concrete aggregate once, not by
                        # rebuilding the allowed interval at each element.
                        # With nonnegative values and legal individual
                        # values, total <= ceiling is exactly equivalent.
                        value=source
                        if len(domain.intervals)==1:
                            lo,hi=domain.lo,domain.hi
                            legal=all(type(v) is int and lo<=v<=hi for v in value)
                        else:legal=all(domain.contains(v) for v in value)
                        require(legal,"Illegal list value or aggregate ceiling: "+f.name)
                        aggregate=sum(value)
                        require(f.sum_max is None or aggregate<=f.sum_max,"Illegal list value or aggregate ceiling: "+f.name)
                        if mode=="check" and choose is not None:
                            remaining=f.sum_max
                            for v in value:
                                current=domain if remaining is None else domain.cap(remaining-(count-1)*domain.lo)
                                if v!=choose(current):raise _BoundaryMismatch
                                if remaining is not None:remaining-=v
                                count-=1
                    else:
                        value=[];remaining=f.sum_max
                        for i in range(count):
                            current=domain
                            if remaining is not None:
                                current=domain.cap(remaining-(count-i-1)*domain.lo)
                            if mode=="build":v=choose(current)
                            else:v=source[i] if i<len(source) and current.contains(source[i]) else current.lo
                            require(current.contains(v),"Illegal list value or aggregate ceiling: "+f.name)
                            value.append(v)
                            if remaining is not None:remaining-=v
                        aggregate=sum(value)
                    # Preserve the legacy empty-list slot in a multi-field line.
                    if mode=="encode":encoded.append(" ".join(map(str,value)))
                out[f.name]=value;context[f.name]=(value,aggregate)
            if mode=="parse":require(cursor==len(tokens),"Unexpected extra input tokens")
            if mode=="encode":lines.append(format_tokens(encoded))
        return out

    def parse(self,raw):
        reader=LineReader(raw,MAX_INPUT)
        result=self._walk(self.root,{},"parse",reader=reader)
        reader.finish();return result
    def validate(self,case):
        self._walk(self.root,{},"check",values=case);return case
    def serialize(self,case):
        lines=[];self._walk(self.root,{},"encode",values=case,lines=lines)
        raw="".join(lines);require(len(raw.encode("utf-8"))<=MAX_INPUT,"Input too large");return raw
    def construct(self,seed,level):
        require(level in LEVELS,"Unknown generation level");rng=random.Random(seed)
        return self._walk(self.root,{},"build",choose=lambda d:d.pick(level,rng))
    def strategy(self):
        # Bounded seeded construction avoids Hypothesis' oversized draw buffer.
        from hypothesis import strategies as st
        return st.integers(0,2**32-1).map(lambda seed:self.construct(seed,"varied"))
    def describe(self):
        """Data-only grammar projection for diagnostics and model planning."""
        def ref(x):return {x.op:x.field} if isinstance(x,Ref) else x
        def steps(record):
            result=[]
            for node in record.nodes:
                if isinstance(node,Repeat):
                    result.append({"repeat":{"name":node.name,"count":ref(node.count),"body":steps(node.body)}})
                else:
                    fields=[]
                    for f in node.fields:
                        row={"name":f.name,"ranges":[list(pair) for pair in f.domain.intervals]}
                        if f.length is not None:row["length"]=ref(f.length)
                        if f.upper is not None:row["upper"]=ref(f.upper)
                        if f.sum_max is not None:row["sum_max"]=f.sum_max
                        fields.append(row)
                    result.append({"line":fields})
            return result
        return {"steps":steps(self.root)}

    def case_schema(self):
        """Structural model-output schema. Runtime still verifies dependencies."""
        def record_schema(record):
            properties={}
            for node in record.nodes:
                if isinstance(node,Repeat):
                    properties[node.name]={"type":"array","items":record_schema(node.body),"minItems":node.min_count,"maxItems":node.max_count}
                else:
                    for f in node.fields:
                        ranges=[{"type":"integer","minimum":a,"maximum":b} for a,b in f.domain.intervals]
                        value=ranges[0] if len(ranges)==1 else {"anyOf":ranges}
                        if f.length is not None:value={"type":"array","items":value,"minItems":f.min_count,"maxItems":f.max_count}
                        properties[f.name]=value
            return {"type":"object","properties":properties,"required":list(record.names),"additionalProperties":False}
        return record_schema(self.root)

    def has_sequences(self):
        return any(isinstance(node,Repeat) or any(f.length is not None for f in node.fields) for node in self.root.nodes)

    def structured_cases(self,seed,limit=8):
        """Bounded constructive mixed values; never alter an already valid input."""
        require(int_value(limit) and 0<=limit<=8,"Invalid structured proposal budget")
        if not self.has_sequences():return
        rng=random.Random(seed);seen=set()
        # Mix boundaries during construction, so later lengths/sums still
        # resolve from the actual chosen earlier prefix.
        for index in range(min(limit,6)):
            position=index%2;pattern=index//2
            def choose(domain):
                nonlocal position
                p=position;position+=1
                if pattern==0:rank=0 if p%2==0 else domain.size-1
                elif pattern==1:rank=0 if p%3 else domain.size-1
                else:rank=rng.choice((0,domain.size-1,domain.size//2))
                return domain.at(rank)
            case=self._walk(self.root,{},"build",choose=choose)
            raw=self.serialize(case)
            if raw not in seen:
                seen.add(raw)
                yield {"case":case,"kind":"composed_mixed_extents","field":"composed_domain"}

    def finite_cases(self,cap=16):
        """Return exact full-case enumeration, or None when not provably small.

        All admitted prefixes extend. A choice with more than cap possible
        ranks proves there are more than cap concrete cases. Bound total
        replay work by structural capacity before attempting enumeration.
        """
        require(int_value(cap) and 1<=cap<=64,"Invalid finite enumeration cap")
        if self.root.items>32 or self.root.records>16:return None
        class Choice(Exception):
            def __init__(self,size):self.size=size
        pending=[()];result=[];work=0
        while pending:
            path=pending.pop();pos=0;work+=1
            if work>cap*64:return None
            def choose(domain):
                nonlocal pos
                if pos==len(path):raise Choice(domain.size)
                rank=path[pos];pos+=1
                return domain.at(rank)
            try:
                c=self._walk(self.root,{},"build",choose=choose)
            except Choice as need:
                if len(result)+len(pending)+need.size>cap:return None
                pending.extend(path+(rank,) for rank in reversed(range(need.size)))
            else:
                result.append(c)
                if len(result)>cap:return None
        return result

    def repair_candidate(self,case):
        """Explicit deterministic shrink transform, never raw-input admission."""
        return self._walk(self.root,{},"repair",values=case)
    def complexity(self,case):
        self.validate(case)
        def measure(record,body):
            items=cost=0
            for node in record.nodes:
                if isinstance(node,Repeat):
                    rows=body[node.name];items+=len(rows)
                    for row in rows:
                        a,b=measure(node.body,row);items+=a;cost+=b
                else:
                    for f in node.fields:
                        raw=body[f.name]
                        if f.length is None:items+=1;cost+=raw-f.domain.lo
                        else:items+=len(raw);cost+=sum(raw)-len(raw)*f.domain.lo
            return items,cost
        return measure(self.root,case)
    def extent_matches(self,case,side):
        require(side in ("minimum","maximum"),"Unknown boundary")
        self.validate(case)
        try:self._walk(self.root,{},"check",values=case,choose=lambda domain:domain.lo if side=="minimum" else domain.hi)
        except _BoundaryMismatch:return False
        return True
    def smaller(self,case,limit=24):
        require(int_value(limit) and 1<=limit<=64,"Invalid shrink budget")
        original=self.complexity(case);seen=set()
        def edits(record,body,path=()):
            for node in record.nodes:
                if isinstance(node,Repeat):
                    rows=body[node.name]
                    for i in sorted({0,len(rows)//2,len(rows)-1}) if rows else ():
                        yield from edits(node.body,rows[i],path+(node.name,i))
                else:
                    for f in node.fields:
                        raw=body[f.name]
                        if f.length is None:
                            if raw>f.domain.lo:
                                yield path+(f.name,),f.domain.lo
                                yield path+(f.name,), (raw+f.domain.lo)//2
                        else:
                            for i in sorted({0,len(raw)//2,len(raw)-1}) if raw else ():
                                if raw[i]>f.domain.lo:
                                    yield path+(f.name,i),f.domain.lo
                                    yield path+(f.name,i),(raw[i]+f.domain.lo)//2
        # Bound attempted full-case copies independently of successful yields.
        from itertools import islice
        from .v4_contracts import digest
        for path,value in islice(edits(self.root,case),limit):
            candidate=deepcopy(case);slot=candidate
            for key in path[:-1]:slot=slot[key]
            slot[path[-1]]=value
            candidate=self.repair_candidate(candidate)
            score=self.complexity(candidate);key=digest(candidate)
            if score<original and key not in seen:
                seen.add(key);yield candidate
