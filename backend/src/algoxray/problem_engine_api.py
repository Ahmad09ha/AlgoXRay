"""Opt-in authoring API. Existing v4 modules and artifact revision stay unchanged."""
import secrets
from fastapi import APIRouter,Request,HTTPException
from .v4_api import Draft
from .v4_gemini import provider_for
from .v4_provider import ProviderError
from .problem_engine_v3 import understand,CompileError,REVISION

def router_for_problem_engine(require_loopback,token):
    router=APIRouter(prefix="/api/v4/problem-engine")
    @router.get("/capabilities")
    def capabilities(request:Request):
        require_loopback(request)
        return {"revision":REVISION,"experimental":True,"lowering_target":2,
                "approval_required":True,"max_model_calls":4,"wall_seconds":180,
                "unsupported":["nested repeats","aggregate constraints","decimal input","graphs/trees","arbitrary predicates","general semantic checker"]}
    @router.post("/draft")
    def draft(body:Draft,request:Request):
        require_loopback(request)
        if not secrets.compare_digest(request.headers.get("x-algoxray-token",""),token):raise HTTPException(403,"Local author session required")
        if body.schema_version!=2:raise HTTPException(422,"V3 preview lowers to schema 2")
        try:
            provider=provider_for(body.model,body.cloud_consent,**({"use_cache":True} if body.use_cache else {}))
            return {**understand(body.statement,body.intake,provider),"model":body.model,"usage":getattr(provider,"usage",{})}
        except ProviderError as exc:raise HTTPException(403 if str(exc)=="cloud_consent_required" else 422,str(exc)) from None
        except CompileError as exc:raise HTTPException(422,{"message":"V3 could not compile an exact supported contract","code":exc.code,"reason":str(exc)[:300]}) from None
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError) as exc:raise HTTPException(422,str(exc)[:300]) from None
    return router
