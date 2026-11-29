"""Private versioned composed packages: explicit development-only boundary.

A native manifest is not a public authoring or catalog manifest. There is
no implicit upgrade, no executable validator, and no owner approval
inferred from source examples. Persist only JSON; compile the grammar at
the private entry point. Public PackageStore/validate_package reject it.
"""
import json,re
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile
from .v4_contracts import digest,serialize,equal
from .v4_domain_grammar import GrammarPlan
from .v4_isolation import MAX_SOURCE,MAX_OUTPUT
from .v4_intake import validate_intake

SCOPE="private_composed_development_v1"

def validate_composed_package(package):
    if type(package) is not dict or not {"scope","manifest","reference","controls","test_plan"}<=set(package)<={"scope","manifest","reference","reference_alt","controls","test_plan","intake"} or package["scope"]!=SCOPE:
        raise ValueError("Expected private composed development package")
    m=package["manifest"]
    if type(m) is not dict or set(m)!={"schema_version","id","title","statement","output","grammar"} or type(m["schema_version"]) is not int or m["schema_version"]!=3:
        raise ValueError("Invalid private composed manifest")
    if type(m["id"]) is not str or not re.fullmatch("[a-z0-9_]{1,60}",m["id"]):
        raise ValueError("Invalid problem id")
    for key,limit in (("title",120),("statement",8000)):
        if type(m[key]) is not str or not 1<=len(m[key])<=limit:
            raise ValueError("Invalid "+key)
    if m["output"] not in ("tokens","exact"):
        raise ValueError("Native development supports only tokens or exact outputs")
    plan=GrammarPlan.compile(m["grammar"])
    for key in ("reference","reference_alt"):
        if key=="reference_alt" and key not in package:continue
        if type(package[key]) is not str or not 1<=len(package[key].encode("utf-8"))<=MAX_SOURCE:
            raise ValueError("Invalid reference source")
    if package.get("reference_alt")==package["reference"]:
        raise ValueError("Alternative reference must be distinct")
    controls=package["controls"]
    if type(controls) is not list or not 2<=len(controls)<=8:
        raise ValueError("Supply 2..8 independently known controls")
    seen={}
    for control in controls:
        if type(control) is not dict or set(control)!={"case","expected","origin"} or control["origin"] not in ("published","independent_calculation","owner_reviewed"):
            raise ValueError("Invalid development control")
        expected=control["expected"]
        if type(expected) is not str or len(expected.encode("utf-8"))>MAX_OUTPUT:
            raise ValueError("Control output exceeds budget")
        stdin=plan.serialize(control["case"])
        if plan.parse(stdin)!=control["case"] or stdin in seen:
            raise ValueError("Invalid or duplicate control")
        seen[stdin]=control
    if "intake" in package:
        validate_intake(package["intake"],m["statement"])
        for sample in package["intake"]["samples"]:
            stdin=plan.serialize(plan.parse(sample["stdin"]))
            control=seen.get(stdin)
            if control is None or control["origin"]!="published" or not equal(m,control["expected"],sample["stdout"]):
                raise ValueError("Source sample missing or disagrees with control")
    if any(c["origin"]=="published" for c in controls):
        if "intake" not in package:
            raise ValueError("Published controls require source intake")
        source={plan.serialize(plan.parse(s["stdin"])):s["stdout"] for s in package["intake"]["samples"]}
        if any(c["origin"]=="published" and (raw not in source or not equal(m,c["expected"],source[raw])) for raw,c in seen.items()):
            raise ValueError("Published control is not a captured source example")
    from .v4_test_plan import validate_test_plan
    validate_test_plan({**package,"manifest":plan})
    return plan

class ComposedPackageStore:
    """Separate, content-addressed development store; no catalog index."""
    def __init__(self,root):self.root=Path(root)
    def save(self,package):
        package=deepcopy(package);validate_composed_package(package)
        key=digest(package);self.root.mkdir(parents=True,exist_ok=True)
        destination=self.root/(key+".json")
        if destination.exists():
            self.load(key);return key
        with NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.root,delete=False) as file:
            temporary=Path(file.name)
            try:
                json.dump(package,file,ensure_ascii=True,allow_nan=False)
                file.close();temporary.replace(destination)
            finally:temporary.unlink(missing_ok=True)
        return key
    def load(self,key):
        if type(key) is not str or not re.fullmatch("[0-9a-f]{64}",key):
            raise ValueError("Invalid private package key")
        package=json.loads((self.root/(key+".json")).read_text(encoding="utf-8"))
        if digest(package)!=key:raise ValueError("Private package hash mismatch")
        validate_composed_package(package)
        return package
