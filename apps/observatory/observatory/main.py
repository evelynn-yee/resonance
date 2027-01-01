"""Observatory's local status page and memory laboratory."""
import base64
import secrets
import logging
from . import operator_api as ops
from . import notebook, space_api, spaces
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from . import VERSION
from .processor import Processor, Reject
from .policy import Submission
from .storage import FIXTURE, Settings, Store

ROOT = Path(__file__).parent
templates = Jinja2Templates(directory=ROOT)
log = logging.getLogger("uvicorn.error")


def local_action(request: Request):
    # A cross-site HTML form cannot add this header. Not authentication.
    if request.headers.get("X-Observatory", request.headers.get("X-Asterkeep")) != "1":
        raise HTTPException(403, "Missing X-Observatory header")


def create_app(config: Path | None = None, data: Path | None = None):
    store = Store(config or Path(os.getenv("OBSERVATORY_CONFIG", "/config")),
                  data or Path(os.getenv("OBSERVATORY_DATA", "/data")))

    processor = Processor(store)
    password = os.getenv('OBSERVATORY_PASSWORD','')
    ingest = os.getenv('OBSERVATORY_INGEST','')
    auth = b'Basic '+base64.b64encode(('owner:'+password).encode())

    @asynccontextmanager
    async def lifespan(app):
        try:
            store.start()
            spaces.recover(store)
        except ValidationError:
            raise RuntimeError("Invalid settings.json; fix instance_name before restarting") from None
        except OSError:
            raise RuntimeError("Cannot initialize mounts. Check /config and /data paths and UID/GID.") from None
        if len(password)<16 or (ingest and (len(ingest)<24 or ingest==password)):
            raise RuntimeError('Set OBSERVATORY_PASSWORD (16+ characters); optional distinct OBSERVATORY_INGEST needs 24+.')
        processor.start()
        try:
            yield
        finally:
            processor.close()

    app = FastAPI(title="Observatory", version=VERSION, lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.middleware('http')
    async def access(request,call_next):
        path=request.url.path
        if path not in ('/health/live','/health/ready'):
            provided=request.headers.get('Authorization','').encode()
            is_owner=secrets.compare_digest(provided,auth)
            is_client=(ingest and path=='/api/v1/intake' and request.method=='POST'
                       and secrets.compare_digest(provided,('Bearer '+ingest).encode()))
            if not (is_owner or is_client):
                return JSONResponse({'detail':'Owner login required'},401,
                                    headers={'WWW-Authenticate':'Basic realm="Observatory"'})
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        return response

    ops.install(app,processor,local_action)
    space_api.install(app,store,local_action)
    @app.get('/model-setup', include_in_schema=False)
    def model_setup():
        from fastapi.responses import FileResponse
        return FileResponse(ROOT / 'models.html', headers={
            'Content-Security-Policy': "default-src 'self'; connect-src 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer'})

    notebook.install(app,store,local_action)

    @app.exception_handler(Reject)
    async def rejected(request, exc):
        return JSONResponse({"detail": exc.reason}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def bad_input(request, exc):
        message = ("Use a name of 1–48 printable characters." if request.url.path == "/api/v1/settings"
                   else "Invalid fields or missing authorization. Check types, lengths and profile settings.")
        return JSONResponse({"detail": message}, status_code=422)

    async def unavailable(request, exc):
        log.error("Storage check failed (%s); check settings.json and both mounts.", type(exc).__name__)
        return JSONResponse({"detail": "Storage unavailable. Check settings.json and both mounts."},
                            status_code=503)

    for kind in (OSError, sqlite3.Error, ValueError, RuntimeError):
        app.add_exception_handler(kind, unavailable)

    @app.get("/health/live")
    def live():
        return {"status": "alive"}

    @app.get("/health/ready")
    def ready():
        store.status()
        if not processor.thread.is_alive():
            raise HTTPException(503, "Queue worker stopped")
        return {"status": "ready"}

    @app.get("/api/v1/status")
    def status(response: Response):
        response.headers["Cache-Control"] = "no-store"
        rt=ops.runtime(store)
        return store.status() | {"scorer":"llama.cpp" if rt["active"] else "mock",
                                 "profile":rt["active"],"paused":rt["paused"],"version": VERSION, "sandbox": processor.overview()}

    @app.post("/api/v1/jobs", status_code=202, dependencies=[Depends(local_action)])
    def submit(item: Submission):
        return {"id": processor.submit(item)}

    @app.get("/api/v1/jobs/{job_id}")
    def job(job_id: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return processor.job(job_id)

    @app.get("/api/v1/records")
    def records(limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0)):
        return processor.records(limit, offset)

    @app.get("/api/v1/records/{job_id}")
    def record(job_id: str):
        detail = processor.job(job_id)
        if "record" not in detail:
            raise Reject(404, "No retained record")
        return detail

    @app.post("/api/v1/examples", status_code=202, dependencies=[Depends(local_action)])
    def examples():
        return {"jobs": processor.run_examples()}

    @app.put("/api/v1/settings", dependencies=[Depends(local_action)])
    def update(settings: Settings):
        store.update(settings)
        return settings

    @app.post("/api/v1/checks", status_code=201, dependencies=[Depends(local_action)])
    async def check(request: Request):
        if await request.body():
            raise HTTPException(400, "Only the built-in fixture is supported")
        from starlette.concurrency import run_in_threadpool
        return {"token": await run_in_threadpool(store.run_check)}

    @app.get("/", include_in_schema=False)
    def dashboard(request: Request):
        return templates.TemplateResponse(request=request, name="index.html",
            context={"state": store.status(), "queue": processor.overview(), "version": VERSION, "fixture": FIXTURE},
            headers={"Cache-Control": "no-store",
                     "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'"})

    return app


app = create_app()
