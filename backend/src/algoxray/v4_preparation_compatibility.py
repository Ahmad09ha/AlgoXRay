"""Revalidate immutable, published suites for replay across engine updates.

Certificates are local evidence bound to exact package, suite, engine and image.
They do not migrate the old preparation history, authorize publication, approve
knowledge, or allow resume of a stale job. Revalidation never changes a catalog.
"""
import json
import os
from pathlib import Path

from .paths import preparation_store
from .v4_contracts import digest
from .v4_run_report import sha

def binding(package,artifact,image):
    from .v4_preparation import engine_revision
    return {"version":1,"scope":"replay_only_current_oracle","package_sha256":digest(package),
            "artifact_sha256":digest(artifact),"old_engine":artifact["engine_revision"],
            "current_engine":engine_revision(),"image_id":image}

def certificate_path(package,artifact,image,root):
    return Path(root)/"compatibility"/(digest(binding(package,artifact,image))+".json")

def expected_rows(artifact):
    return [{"test_id":r["id"],"input_sha256":sha(r["stdin"]),
             "output_sha256":sha(r["expected"]),"oracle_repetitions":2} for r in artifact["tests"]]

def require_certificate(package,artifact,image,root=None):
    # Same store the server and tools/revalidate_published_suites.py use (AX-R3-005).
    if root is None:root=preparation_store()
    if not root:raise ValueError("Legacy replay requires a configured revalidation store")
    try:
        path=certificate_path(package,artifact,image,root)
        data=json.loads(path.read_text(encoding="utf-8"))
        if data!={"binding":binding(package,artifact,image),"observations":expected_rows(artifact)}:
            raise ValueError("Legacy replay certificate does not match exact saved evidence")
    except (OSError,KeyError,TypeError,ValueError) as exc:
        raise ValueError("Prepared suite needs current-oracle revalidation") from exc
    return data

def revalidate(package,artifact,image,root,*,run=None,progress=None):
    from .v4_preparation import (Session,PreparationLimits,engine_revision,
                                 _validate_saved_artifact,_image_id)
    from .v4_engine import oracle
    from .v4_isolation import execute_stdio
    from .v4_preparation_jobs import atomic_json
    image=_image_id(image)
    if artifact.get("image_id")!=image:
        raise ValueError("Legacy worker image changed; full preparation required")
    _validate_saved_artifact(package,artifact,legacy=True)
    record_binding=binding(package,artifact,image)
    try:return require_certificate(package,artifact,image,root)
    except ValueError:pass
    budget=2*len(artifact["tests"])*(1+int("reference_alt" in package))
    session=Session(PreparationLimits(wall_seconds=600,worker_calls=max(1,budget)),image,run or execute_stdio,None)
    observations=[]
    for i,row in enumerate(artifact["tests"]):
        for _ in range(2):
            actual=oracle(package,row["stdin"],session.execute,case=row["case"])
            if actual.get("status")!="ok" or actual.get("stdout")!=row["expected"]:
                raise ValueError("Current oracle disagrees with archived test "+row["id"][:12])
        observations.append(expected_rows({"tests":[row]})[0])
        if progress:progress(i+1,len(artifact["tests"]))
    if engine_revision()!=record_binding["current_engine"]:
        raise ValueError("Engine changed during legacy revalidation")
    data={"binding":record_binding,"observations":observations}
    atomic_json(certificate_path(package,artifact,image,root),data)
    return require_certificate(package,artifact,image,root)
