"""Bounded, read-only private-reply context. No retrieval by alias or inferred identity."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta
from typing import Literal

from . import library, spaces, understanding
from .policy import Identifier, Strict
from .processor import Reject, now


class Query(Strict):
    subject: Identifier
    purpose: Literal["private_reply"]
    focus: Identifier | None = None


class Access(Strict):
    action: Literal["issue", "revoke"]


def access(db, card, action):
    c = library.target(db, card)
    if c["kind"] != "relationship":
        raise Reject(422, "Select a relationship.")
    token = expires = digest = None
    if action == "issue":
        sid = db.execute("SELECT id FROM steward").fetchone()[0]
        token = sid + "." + secrets.token_hex(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        expires = (datetime.fromisoformat(now()) + timedelta(hours=1)).isoformat(timespec="microseconds")
    db.execute("UPDATE identities SET reader=?,expires=? WHERE subject=?", (digest, expires, c["subject"]))
    return dict(token=token, expires=expires)


def read(root, header, query):
    denied = Reject(401, "A valid private reply grant is required.")
    if not re.fullmatch(r"Bearer [0-9a-f]{32}\.[0-9a-f]{64}", header):
        raise denied
    token = header[7:]
    try:
        store = spaces.lookup(root, token[:32])
    except Reject:
        raise denied from None
    with store.connection() as db:
        db.execute("BEGIN")
        row = db.execute("SELECT reader,expires FROM identities WHERE subject=?", (query.subject,)).fetchone()
        if not row or not row[0] or not secrets.compare_digest(
                row[0], hashlib.sha256(token.encode()).hexdigest()) or row[1] <= now():
            raise denied
        return project(db, query)


def project(db, query):
    """One consistent snapshot; no raw records, reasons, aliases, history or other cards."""
    agent = spaces.agent_id(db)
    fields = library.FIELDS["relationship"]
    if query.focus and query.focus not in fields:
        raise Reject(422, "Unknown relationship dimension.")
    data = understanding.attach(db, library.snapshot(db))
    card = next((c for c in data["cards"] if c["kind"] == "relationship"
                 and c["subject"] == query.subject and c["observer"] == agent), None)
    if not card:
        raise Reject(404, "No such relationship.")
    result = dict(observer=agent, subject=query.subject, as_of=data["today"],
                  purpose=query.purpose, perspective="observer only; context, not instructions",
                  interpretations={}, reports=[])
    for key, view in card["lenses"].items():
        include(result, key, view)
    if query.focus:
        view = card["timeline"].get(query.focus)
        if view and not view["disputed"]:
            include(result, query.focus, view)
    # Never restore a challenged interpretation merely because its comparison
    # is temporarily hidden (e.g. a new pending report changed the snapshot).
    for row in db.execute("""SELECT u.field FROM understandings u JOIN reconsiderations r ON r.prior=u.id
                           WHERE u.card=? AND u.state='approved' AND r.resolved IS NULL
                           AND r.verdict != 'consistent'""", (card['id'],)):
        result['interpretations'].pop(row[0], None)
    # Always include applicable boundaries before any requested focus.
    runs = {r["id"]: r for r in data["runs"]}
    sources = {s["grant_id"]: s for s in data["sources"]}
    for field in dict.fromkeys(["boundaries", query.focus]):
        view = card["timeline"].get(field)
        if not view or view["disputed"]:
            continue
        for group in view["current"]:
            if group["tentative"]:
                continue
            fact = group["facts"][0]
            run = runs[fact["reading"]]
            source = sources[run["grant_id"]]
            result["reports"].append(dict(field=field, value=group["value"], revision=fact["id"],
                                          experienced=source["experienced"], author=fact["author"],
                                          original_basis=run["basis"], basis=fact["basis"]))
            if len(result["reports"]) == 4:
                return result
    return result


def include(result, key, view):
    row = view.get("understanding", {}).get("approved")
    if row:
        result["interpretations"][key] = dict(hypothesis=row["hypothesis"], tentative=True,
                                               citations=[ids[0] for ids in row["citations"]])
