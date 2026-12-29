"""Disposable, read-only active memory rehearsal. Never mounted by the web app."""
import hashlib
import json
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from . import identities, library, spaces
from .handoff import NO_STORE, SCOPE, millis


# Independent of the plugin. A single disposable process owns both invented spaces.
ROUTES = [dict(SCOPE, agentId=agent, senderId=peer, chatId=peer, channelId=peer,
               sessionKey=f"agent:{agent}:invented:direct:{peer}", sessionId=SCOPE["sessionId"][:-1] + str(i),
               purpose="synthetic_active_v2")
          for i, (agent, peer) in enumerate((("rook", "kit"), ("rook", "owl"),
                                             ("owl", "rook"), ("owl", "kit")), 1)]


def reviewed(snapshot, agent):
    """Only current, reviewed, stated facts. Never guess between conflicting readings."""
    approved = {r["id"] for r in snapshot["runs"] if r["state"] in ("accepted", "revised")
                and r["basis"] == "stated"}
    values = {}
    for card in snapshot["cards"]:
        if card["observer"] != agent or card["kind"] not in ("person", "relationship"):
            continue
        for field, view in card["timeline"].items():
            if view["disputed"] or len(view["current"]) != 1:
                continue
            group = view["current"][0]
            if not group["tentative"] and group["facts"] and all(f["reading"] in approved for f in group["facts"]):
                values[card["subject"], card["kind"], field] = group["value"]
    return values


def directory(people, values):
    rows = []
    for person in people:
        subject = person["subject"]
        extra = values.get((subject, "person", "aliases"), "").split(",")
        extra.append(values.get((subject, "person", "preferred_name"), ""))
        aliases = dict.fromkeys(person["aliases"] + [a.strip() for a in extra if a.strip()])
        rows.append(dict(id=subject, label=person["label"], aliases=list(aliases)))
    return rows


def card(subject, values):
    fields = {}
    for key, kind, field in (("boundary", "relationship", "boundaries"),
                             ("person", "person", "preferences"),
                             ("relationship", "relationship", "interaction")):
        if (subject, kind, field) in values:
            fields[key] = values[subject, kind, field]
    return dict(id=subject, fields=fields)


def conversation(route):
    """Only this disposable adapter knows the four fictional routes and their kinds."""
    def account(kind, key):
        return identities.Account(harness=route["channel"], instance=route["accountId"],
                                  kind=kind, external_id=key)

    kind = "human" if route["senderId"] == "kit" else "agent"
    return identities.Conversation(observer=account("agent", route["agentId"]),
                                   sender=account(kind, route["senderId"]))


class ActiveGrant:
    def __init__(self, root):
        self.root = root
        # Pin both link incarnations. Linking a new account never extends a running grant.
        self.bindings = {pair: identities.resolve(root, pair) for pair in map(conversation, ROUTES)}
        self.token = secrets.token_hex(32)
        self.expires = millis() + 120_000

    def valid(self, header):
        return bool(self.token and millis() < self.expires and header.isascii()
                    and secrets.compare_digest(header, "Bearer " + self.token))

    def project(self, query):
        if not isinstance(query, dict):
            return None
        route = {k: query.get(k) for k in SCOPE}
        if route not in ROUTES or set(query) not in (set(route), set(route) | {"revision", "subjects"}):
            return None
        pair = conversation(route)
        match = self.bindings.get(pair)
        if not match or match != identities.resolve(self.root, pair):
            return None
        agent, peer = match.observer, match.subject
        with spaces.lookup(self.root, match.space).connection() as db:
            db.execute("BEGIN")
            if (spaces.agent_id(db) != agent or
                    db.execute("SELECT id FROM steward").fetchone()[0] != match.space):
                return None
            people = spaces.identities(db)
            values = reviewed(library.snapshot(db), agent)
        subjects = {p["subject"] for p in people} - {agent}
        if peer not in subjects or match != identities.resolve(self.root, pair):
            return None
        rows = directory(people, values)
        versions = [p["version"] for p in people]
        revision = hashlib.sha256(json.dumps([route, match.links, rows, versions], sort_keys=True).encode()).hexdigest()
        result = dict(scope=query, expiresAt=min(self.expires, millis() + 1000))
        if query == route:
            return dict(result, observer=agent, partner=peer, directory=rows, revision=revision)
        ids = query["subjects"]
        if (query["revision"] != revision or not isinstance(ids, list) or not 1 <= len(ids) <= 3
                or ids[0] != peer or not all(isinstance(i, str) and i in subjects for i in ids)
                or len(set(ids)) != len(ids)):
            return None
        return dict(result, cards=[card(i, values) for i in ids])


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate key")
    return obj


def reader(grant):
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)

    @app.post("/synthetic/v2/active")
    async def active(request: Request):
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
        try:
            query = json.loads(body.decode(), object_pairs_hook=unique)
        except (ValueError, RecursionError):
            return denied
        result = grant.project(query)
        if result is None or not grant.valid(auth[0]):
            return denied
        return JSONResponse(result, headers=NO_STORE)

    return app
