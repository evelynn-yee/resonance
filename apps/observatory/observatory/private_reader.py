"""Bounded POST-only transport for the disposable readers, never mounted by the web app."""
import json

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response

from .handoff import NO_STORE


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key")
    return obj


def private_reader(grant, path, limit):
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)

    @app.post(path)
    async def lookup(request: Request):
        denied = Response(status_code=403, headers=NO_STORE)
        auth = request.headers.getlist("authorization")
        if (len(auth) != 1 or not grant.valid(auth[0]) or request.url.query
                or request.headers.get("content-type") != "application/json"):
            return denied
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > limit:
                return denied
            body.extend(part)
        try:
            query = json.loads(body.decode(), object_pairs_hook=unique)
        except (ValueError, RecursionError):
            return denied
        result = await run_in_threadpool(grant.project, query)
        if result is None or not grant.valid(auth[0]):
            return denied
        return JSONResponse(result, headers=NO_STORE)

    return app
