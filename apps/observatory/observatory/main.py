"""Owner-only Observatory notebook. Inference runs separately."""
import base64
import logging
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import VERSION, notebook, space_api, spaces
from .common import Reject
from .storage import Store

ROOT = Path(__file__).parent
log = logging.getLogger("uvicorn.error")


def local_action(request: Request):
    # A cross-site HTML form cannot add this header. Not authentication.
    if request.headers.get("X-Observatory") != "1":
        raise HTTPException(403, "Missing X-Observatory header")


def create_app(config: Path | None = None, data: Path | None = None):
    store = Store(config or Path(os.getenv("OBSERVATORY_CONFIG", "/config")),
                  data or Path(os.getenv("OBSERVATORY_DATA", "/data")))
    password = os.getenv('OBSERVATORY_PASSWORD', '')
    auth = b'Basic ' + base64.b64encode(('owner:' + password).encode())

    @asynccontextmanager
    async def lifespan(app):
        if len(password) < 16:
            raise RuntimeError('Set OBSERVATORY_PASSWORD (16+ characters).')
        try:
            store.start()
            spaces.recover(store)
        except OSError:
            raise RuntimeError("Cannot initialize mounts. Check /config and /data paths and UID/GID.") from None
        yield

    app = FastAPI(title="Observatory", version=VERSION, lifespan=lifespan,
                  docs_url=None, redoc_url=None)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

    @app.middleware('http')
    async def access(request, call_next):
        if request.url.path not in ('/health/live', '/health/ready') and not secrets.compare_digest(
                request.headers.get('Authorization', '').encode(), auth):
            return JSONResponse({'detail': 'Owner login required'}, 401,
                                headers={'WWW-Authenticate': 'Basic realm="Observatory"', 'Cache-Control': 'no-store'})
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    space_api.install(app, store, local_action)
    notebook.install(app, store, local_action)

    @app.get('/', include_in_schema=False)
    def home():
        return FileResponse(ROOT / 'notebook.html', headers={
            'Content-Security-Policy': "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            'Referrer-Policy': 'no-referrer'})

    @app.get('/model-setup', include_in_schema=False)
    def model_setup():
        return FileResponse(ROOT / 'models.html', headers={
            'Content-Security-Policy': "default-src 'self'; connect-src 'none'; form-action 'none'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            'Referrer-Policy': 'no-referrer'})

    @app.exception_handler(Reject)
    async def rejected(request, exc):
        return JSONResponse({"detail": exc.reason}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def bad_input(request, exc):
        return JSONResponse({"detail": "Invalid notebook fields. Check types and lengths."}, status_code=422)

    async def unavailable(request, exc):
        log.error("Storage check failed (%s); check both mounts.", type(exc).__name__)
        return JSONResponse({"detail": "Storage unavailable. Check both mounts."}, status_code=503)

    for kind in (OSError, sqlite3.Error, ValueError, RuntimeError):
        app.add_exception_handler(kind, unavailable)

    @app.get("/health/live")
    def live():
        return {"status": "alive"}

    @app.get("/health/ready")
    def ready():
        spaces.require_current(store)
        return {"status": "ready"}

    @app.get("/api/v1/status")
    def status():
        return store.status() | {"version": VERSION}

    return app


app = create_app()
