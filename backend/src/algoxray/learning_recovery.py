"""Trace-anchored deterministic counterfactual candidates; never executes source."""
import ast
import hashlib
import re
from copy import deepcopy

MAX_PROBES=3
MAX_SOURCE=16000
BOUNDARY_EDITS={"Lt_to_LtE","LtE_to_Lt","Gt_to_GtE","GtE_to_Gt"}

def stated_initial_value(statement,value):
    """Conservative explicit initial-state evidence, not numeric coincidence."""
    if type(value) is not int or not isinstance(statement,str):return False
    patterns=(r"\binitial value of [A-Za-z_]\w*\s+(?:is|equals)\s*([+-]?\d+)\b(?=\s*(?:[.!?](?!\d)|$))",
              r"\binitially\s+[A-Za-z_]\w*\s*(?:is|equals|=)\s*([+-]?\d+)\b(?=\s*(?:[.!?](?!\d)|$))",
              r"\b[A-Za-z_]\w*\s+(?:starts|begins)\s+(?:at|with)\s*([+-]?\d+)\b(?=\s*(?:[.!?](?!\d)|$))")
    values=[int(m.group(1)) for pattern in patterns for m in re.finditer(pattern,statement[:8000],re.I) if len(m.group(1))<=18]
    return bool(values) and set(values)=={value}

def _integer(node,env):
    if isinstance(node,ast.Constant) and type(node.value) is int:value=node.value
    elif isinstance(node,ast.Name) and type(env.get(node.id)) is int:value=env[node.id]
    else:return None
    return value if abs(value)<=10**15 else None

def _one(node):
    return isinstance(node,ast.Constant) and type(node.value) is int and node.value==1

def _ceiling(node):
    a,b=node.left,node.right
    return ast.BinOp(left=ast.BinOp(left=ast.BinOp(left=deepcopy(a),op=ast.Add(),right=deepcopy(b)),op=ast.Sub(),right=ast.Constant(1)),op=ast.FloorDiv(),right=deepcopy(b))

def arithmetic_candidates(source,events):
    """Observed integer rounding alternatives; up to three edits on one line."""
    if not isinstance(source,str) or len(source.encode("utf-8"))>MAX_SOURCE:return []
    try:tree=ast.parse(source);nodes=list(ast.walk(tree))
    except (SyntaxError,ValueError,RecursionError):return []
    if len(nodes)>1200:return []
    by_line={}
    for e in events:
        if e.get("kind")=="line" and type(e.get("locals")) is dict:
            by_line.setdefault(e.get("line"),[]).append(e["locals"])
    parents={id(child):parent for parent in nodes for child in ast.iter_child_nodes(parent)}
    proposed=[]
    for index,node in enumerate(nodes):
        if not isinstance(node,ast.BinOp):continue
        plus_one=isinstance(node.op,ast.Add) and (_one(node.left) or _one(node.right))
        if plus_one:division=node.right if _one(node.left) else node.left
        elif isinstance(node.op,ast.FloorDiv):
            parent=parents.get(id(node))
            if isinstance(parent,ast.BinOp) and isinstance(parent.op,ast.Add) and (_one(parent.left) or _one(parent.right)):continue
            division=node
        else:continue
        if not isinstance(division,ast.BinOp) or not isinstance(division.op,ast.FloorDiv):continue
        if not all(isinstance(x,(ast.Name,ast.Constant)) for x in (division.left,division.right)):continue
        for env in by_line.get(node.lineno,[]):
            a,b=_integer(division.left,env),_integer(division.right,env)
            if a is None or b is None or a<0 or b<=0:continue
            if (a%b==0)==plus_one:
                proposed.append((index,node.lineno,"floor_plus_one_to_ceiling" if plus_one else "floor_to_ceiling",_ceiling(division)))
                break
    groups={}
    for item in proposed:groups.setdefault((item[1],item[2]),[]).append(item)
    choices=[g for g in groups.values() if 2<=len(g)<=3]+[[x] for x in proposed]
    output=[];seen=set()
    for group in choices[:12]:
        try:
            changed=deepcopy(tree);new_nodes=list(ast.walk(changed))
            replace={id(new_nodes[index]):deepcopy(new) for index,_,_,new in group}
            class Replace(ast.NodeTransformer):
                def visit(self,node):
                    return replace[id(node)] if id(node) in replace else super().visit(node)
            source_out=ast.unparse(ast.fix_missing_locations(Replace().visit(changed)))+"\n"
            compile(source_out,"<learning-candidate>","exec")
        except (SyntaxError,ValueError,TypeError,RecursionError):continue
        identity=hashlib.sha256(source_out.encode("utf-8")).hexdigest()
        if identity in seen or len(source_out.encode("utf-8"))>MAX_SOURCE:continue
        seen.add(identity)
        output.append({"id":identity,"source":source_out,"line":group[0][1],
                       "change":group[0][2]+("_group" if len(group)>1 else ""),
                       "family":"arithmetic_rounding","evidence_rank":0,"edit_count":len(group)})
    return output

def rank_candidates(items,events,observations):
    executed={e.get("line") for e in events if e.get("kind")=="line"}
    focused={h.get("line") for h in observations if h.get("level")==3}
    def key(item):
        rank=item.get("evidence_rank",1 if item.get("change") in BOUNDARY_EDITS else 2)
        return (item.get("line") not in executed,rank,item.get("line") not in focused,
                item.get("family") not in ("comparison","arithmetic","loop_bound","index"))
    seen=set();result=[]
    for item in sorted(items,key=key):
        if item["id"] not in seen:
            seen.add(item["id"]);result.append(item)
    return result

def recover(pool,events,experiments,probe):
    """Bound total exact-witness probes; stop on an inconclusive result."""
    if any(x["status"] in ("inconclusive","witness_passed") for x in experiments):return None
    executed={e.get("line") for e in events if e.get("kind")=="line"}
    tried={e["candidate_sha256"] for e in experiments}
    for candidate in pool.values():
        if len(experiments)>=MAX_PROBES:break
        if candidate["id"] in tried or candidate["line"] not in executed:continue
        if candidate.get("family") in ("initialization","literal"):continue
        outcome=probe(candidate)
        experiments.append({"line":candidate["line"],"change":candidate["change"],
                            "candidate_sha256":candidate["id"],"status":outcome,"selected_by":"deterministic_recovery"})
        tried.add(candidate["id"])
        if outcome=="witness_passed":return candidate
        if outcome!="witness_still_fails":break
    return None
