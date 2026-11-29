"""Lossless internal migration of the simple V2 integer grammar subset.

Existing persisted manifests, cases, seeds and output policies are unchanged.
Unsupported field semantics deliberately use the existing runtime; failure
to compile an otherwise admitted legacy layout never widens its domain.
This adapter does not accept native grammars from public APIs.
"""
from .v4_domain_grammar import GrammarPlan

def project_simple_v2(manifest):
    if type(manifest) is not dict or manifest.get("schema_version")!=2 or manifest.get("relations") or "constraints" in manifest:
        return None
    fields=manifest.get("fields");layout=manifest.get("lines")
    if type(fields) is not list or type(layout) is not list:return None
    converted={}
    base={"name","kind","min","max"}
    for f in fields:
        if type(f) is not dict:return None
        keys=set(f);kind=f.get("kind")
        if kind=="int" and keys==base:
            row={"name":f["name"],"ranges":[[f["min"],f["max"]]]}
        elif kind=="ints" and keys in (base|{"length"},base|{"length_from"}):
            row={"name":f["name"],"ranges":[[f["min"],f["max"]]],
                 "length":f["length"] if "length" in f else {"ref":f["length_from"]}}
        else:return None
        key=f["name"]
        if type(key) is not str or key in converted:return None
        converted[key]=row
    if not fields or not layout or any(type(row) is not list or not row or any(type(key) is not str for key in row) for row in layout):return None
    if [key for row in layout for key in row]!=list(converted):return None
    steps=[{"line":[converted[key] for key in row]} for row in layout]
    if "repeat" in manifest:
        rep=manifest["repeat"]
        if type(rep) is not dict or set(rep)!={"min","max"} or "t" in converted or "cases" in converted:return None
        steps=[{"line":[{"name":"t","ranges":[[rep["min"],rep["max"]]]}]},
               {"repeat":{"name":"cases","count":{"ref":"t"},"body":steps}}]
    try:return GrammarPlan.compile({"steps":steps})
    except ValueError:
        # The compositional compiler has an additional conservative object
        # budget. Its rejection is not an admission decision about V2.
        return None
