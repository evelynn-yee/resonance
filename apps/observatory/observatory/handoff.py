"""Opt-in synthetic request reader. Not mounted in the Observatory web app."""
import json
import secrets
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from . import library

# Independent of the client and deliberately not configurable in this pilot.
# The host must separately establish the audience. A scope is not proof.
SCOPE = dict(agentId="rook", sessionKey="agent:rook:invented:direct:kit",
             sessionId="00000000-0000-4000-8000-000000000001", channel="invented",
             messageProvider="invented", accountId="paper-stage", channelId="kit",
             chatId="kit", senderId="kit", modelProviderId="fixture-only",
             modelId="no-inference", purpose="synthetic_request_v1")
NO_STORE = {"Cache-Control": "no-store"}


def millis():
    return time.time_ns() // 1_000_000


def identity(db):
    row = db.execute("""SELECT steward.id, identities.version FROM steward, identities
                        WHERE steward.agent=? AND identities.subject=?""",
                     (SCOPE["agentId"], SCOPE["senderId"])).fetchone()
    return tuple(row) if row else None


class Grant:
    """Process-local capability for one space, identity revision, route and field."""
    def __init__(self, store):
        self.store = store
        with store.connection() as db:
            self.binding = identity(db)
        if not self.binding:
            raise ValueError("Wrong rehearsal space or subject")
        self.token = secrets.token_hex(32)
        self.expires = millis() + 120_000

    def revoke(self):
        self.token = None

    def valid(self, header):
        return bool(self.token and millis() < self.expires and header.isascii()
                    and secrets.compare_digest(header, "Bearer " + self.token))

    def project(self):
        with self.store.connection() as db:
            db.execute("BEGIN")
            if self.binding != identity(db):
                return None
            snapshot = library.snapshot(db)
            reviewed = {r["id"] for r in snapshot["runs"] if r["state"] in ("accepted", "revised")
                        and r["basis"] == "stated"}
            for card in snapshot["cards"]:
                if (card["kind"], card["observer"], card["subject"]) != ("person", "rook", "kit"):
                    continue
                view = card["timeline"].get("preferences")
                if not view or view["disputed"] or len(view["current"]) != 1:
                    break
                group = view["current"][0]
                if not group["tentative"] and all(f["reading"] in reviewed for f in group["facts"]):
                    return {"person": group["value"]}
        return {}


def reader(grant):
    """Only for a disposable space on a private socket. No issue/write routes."""
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)

    @app.post("/synthetic/v1/read")
    async def read(request: Request):
        denied = Response(status_code=403, headers=NO_STORE)
        auth = request.headers.getlist("authorization")
        if (len(auth) != 1 or not grant.valid(auth[0]) or request.url.query
                or request.headers.get("content-type") != "application/json"):
            return denied
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > 1024:
                return denied
            body.extend(part)
        # Reject duplicate keys, unexpected fields and any transcript content.
        try:
            pairs = json.loads(body.decode(), object_pairs_hook=list)
            if not body.lstrip().startswith(b"{") or len(pairs) != len(SCOPE) or dict(pairs) != SCOPE:
                return denied
        except (UnicodeError, ValueError, TypeError):
            return denied
        cards = grant.project()
        if cards is None or not grant.valid(auth[0]):
            return denied
        return JSONResponse(dict(scope=SCOPE, expiresAt=min(millis() + 1000, grant.expires),
                                 cards=cards), headers=NO_STORE)

    return app
