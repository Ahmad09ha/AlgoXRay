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

# A run of the current oracle that did not finish is no evidence about its
# output. Only these statuses may be repeated, a bounded number of times; an
# exception, a different output or an oracle disagreement fails at once.
UNFINISHED = ("timeout",)
UNFINISHED_ATTEMPTS = 3

def revalidation_seconds(artifact):
    """Per-run limit for the current oracle on archived tests.

    Preparation keeps an optional test only when the uninstrumented reference
    executes within TIME_HEADROOM of the worker limit, measured inside the
    guest. The host's benchmark clock runs from the guest's ready signal to the
    container's exit, so it also counts reading the input, writing up to 1 MB
    of output and the container exit (a 1.24 MB Buy a Ticket test: 532 ms of
    execution, 804 ms on the host clock, 1390 ms in all, on an idle machine).
    Under load that leaves no margin at the preparation limit. Revalidation
    certifies output identity only: the certificate binds output hashes, and
    replay uses the archived outputs without running the reference. So the
    limit gives the admitted reference its own headroom back (limit/headroom),
    within the worker's 3 s maximum; it changes no student run or verdict.
    """
    from .v4_preparation import TIME_HEADROOM
    prepared=artifact.get("limits",{}).get("worker_seconds",1.0)
    if type(prepared) not in (int,float) or not .05<=prepared<=3:
        raise ValueError("Archived suite has no valid worker limit")
    return min(3.0,round(prepared/TIME_HEADROOM,3))

def _describe(actual):
    status=actual.get("status")
    if status=="timeout" and type(actual.get("basis")) is str:
        return status+" ("+actual["basis"]+")"
    if type(actual.get("detail")) is str:
        return str(status)+" ("+actual["detail"]+")"
    return str(status)

def observe(package,row,run,*,attempts=UNFINISHED_ATTEMPTS,log=None):
    """One current-oracle observation of an archived test, or a ValueError saying why not.

    "Did not finish" (a timeout, repeated at most `attempts` times; transient
    worker start failures are retried inside the session) is reported apart
    from "disagrees" (a finished run whose output differs, or any other
    status), which is never repeated.
    """
    from .v4_engine import oracle
    label=row["id"][:12]
    for attempt in range(1,attempts+1):
        actual=oracle(package,row["stdin"],run,case=row["case"])
        status=actual.get("status")
        if status=="ok":
            if actual.get("stdout")!=row["expected"]:
                raise ValueError("Current oracle disagrees with archived test "+label+": output differs")
            if log and attempt>1:log({"test_id":label,"event":"finished_after_unfinished_runs","attempts":attempt})
            return actual
        if status not in UNFINISHED:
            raise ValueError("Current oracle disagrees with archived test "+label+": status "+_describe(actual))
        if log:log({"test_id":label,"event":"unfinished_run","attempt":attempt,"status":_describe(actual)})
    raise ValueError("Current oracle did not finish archived test "+label+": status "+_describe(actual)
                     +" in "+str(attempts)+" attempts")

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

def revalidate(package,artifact,image,root,*,run=None,progress=None,log=None):
    from .v4_preparation import (Session,PreparationLimits,StopPreparation,engine_revision,
                                 _validate_saved_artifact,_image_id,INFRASTRUCTURE_RETRIES)
    from .v4_isolation import execute_stdio
    from .v4_preparation_jobs import atomic_json
    image=_image_id(image)
    if artifact.get("image_id")!=image:
        raise ValueError("Legacy worker image changed; full preparation required")
    _validate_saved_artifact(package,artifact,legacy=True)
    record_binding=binding(package,artifact,image)
    try:return require_certificate(package,artifact,image,root)
    except ValueError:pass
    per_run=1+int("reference_alt" in package)
    budget=2*len(artifact["tests"])*per_run
    # Room for a bounded number of repeated runs over the whole suite, not per test:
    # every repeat, of an unfinished run or of a worker that failed to start, is a
    # worker call counted against this budget.
    budget+=min(budget,8*per_run*max(UNFINISHED_ATTEMPTS-1,INFRASTRUCTURE_RETRIES))
    session=Session(PreparationLimits(wall_seconds=600,worker_calls=min(2000,max(1,budget)),
                                      worker_seconds=revalidation_seconds(artifact)),
                    image,run or execute_stdio,None)
    observations=[]
    try:
        for i,row in enumerate(artifact["tests"]):
            for _ in range(2):
                observe(package,row,session.execute,log=log)
            observations.append(expected_rows({"tests":[row]})[0])
            if progress:progress(i+1,len(artifact["tests"]))
    except StopPreparation as exc:
        raise ValueError("Current oracle revalidation stopped before archived test "+row["id"][:12]
                         +" finished: "+str(exc)) from None
    if log and any(c.get("retry")=="retried" for c in session.calls):
        log({"event":"worker_start_retries","count":sum(c.get("retry")=="retried" for c in session.calls)})
    if engine_revision()!=record_binding["current_engine"]:
        raise ValueError("Engine changed during legacy revalidation")
    data={"binding":record_binding,"observations":observations}
    atomic_json(certificate_path(package,artifact,image,root),data)
    return require_certificate(package,artifact,image,root)
