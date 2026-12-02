"""AlgoXRay web app: home, student catalog, teacher page and the advanced operator page.

Student code runs only in the isolated worker (v4 routes). The first-generation
engine and its classic page were retired on the release/final branch; they are
recoverable from tag pre-cleanup-2026-12-03.
"""
import os
import secrets
from importlib.metadata import version
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .paths import ROOT, WEB


CUSTOM_CODE_ENABLED = os.getenv("ALGOXRAY_CUSTOM_CODE", "1") == "1"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALGOXRAY_ALLOWED_HOSTS", "127.0.0.1,localhost,[::1],testserver").split(",") if h.strip()]


def require_loopback(request):
    if not CUSTOM_CODE_ENABLED:
        raise HTTPException(403, "Custom code is disabled in this deployment")
    if not request.client or request.client.host not in {"127.0.0.1", "::1", "testclient"}:
        raise HTTPException(403, "Custom code is restricted to this local computer")


app = FastAPI(title="AlgoX-Ray", version=__version__, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
custom_code_token = secrets.token_urlsafe(32)


@app.middleware("http")
async def local_boundary(request: Request, call_next):
    if request.method == "POST":
        max_body = 196608 if request.url.path == "/api/v4/catalog/recheck" else 65536
        origin = request.headers.get("origin")
        if origin and (urlsplit(origin).scheme not in ("http", "https") or urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"detail": "Cross-origin analysis is disabled"}, status_code=403)
        try:
            content_length = int(request.headers.get("content-length", "0"))
        except ValueError:
            return JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)
        if content_length < 0 or content_length > max_body:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
        body = await request.body()
        if len(body) > max_body:
            return JSONResponse({"detail": "Request too large"}, status_code=413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
    return response


@app.get("/api/health")
def health():
    return {"status": "ready", "version": __version__, "execution_mode": "local_trusted" if CUSTOM_CODE_ENABLED else "catalog_only",
            "custom_code": CUSTOM_CODE_ENABLED, "hypothesis": version("hypothesis"), "networkx": version("networkx")}


@app.get("/api/session")
def local_session(request: Request):
    require_loopback(request)
    return {"custom_code_token": custom_code_token, "max_source_bytes": 32768}


@app.get("/")
def index():
    """DE-24: home page with two doors (student, teacher)."""
    return FileResponse(WEB / "home.html")


@app.get("/poster", include_in_schema=False)
def poster():
    path = ROOT / "docs" / "poster.html"
    if not path.exists():
        raise HTTPException(404, "Poster has not been generated")
    return FileResponse(path)


from .v4_api import router_for
_v4_router = router_for(require_loopback, custom_code_token)
app.include_router(_v4_router)
from .learning_hints import router_for_learning
app.include_router(router_for_learning(_v4_router, require_loopback))
from .problem_engine_api import router_for_problem_engine
app.include_router(router_for_problem_engine(require_loopback, custom_code_token))


@app.get("/v4", include_in_schema=False)
def v4_page():
    return FileResponse(WEB / "v4.html")


@app.get("/v4/teacher", include_in_schema=False)
def v4_teacher_page():
    """DE-24: the teacher door."""
    page = WEB / "v4-teacher.html"
    if page.is_file():
        return FileResponse(page)
    return RedirectResponse("/v4", status_code=307)


@app.get("/v4/catalog", include_in_schema=False)
def v4_catalog_page(request: Request):
    require_loopback(request)
    return FileResponse(WEB / "v4-catalog.html")


app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
