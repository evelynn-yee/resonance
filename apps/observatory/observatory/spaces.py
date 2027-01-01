"""Owner-managed spaces. User-supplied names are never paths or credentials."""
import json
import re
from typing import Annotated
from uuid import uuid4

from pydantic import Field, field_validator

from .policy import Identifier, Strict
from .processor import Reject
from .storage import SCHEMA_VERSION, Store

Label = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[^\x00-\x1f\x7f]+$")]


class Agent(Strict):
    agent: Identifier


class Contact(Strict):
    subject: Identifier
    label: Label
    aliases: list[Label] = Field(default_factory=list, max_length=12)

    @field_validator("aliases")
    @classmethod
    def distinct(cls, values):
        if len({v.casefold() for v in values}) != len(values):
            raise ValueError("Repeated alias")
        return values


class Identity(Contact):
    previous: int = Field(ge=0)


def registry(root):
    with root.connection() as db:
        if db.execute("SELECT 1 FROM steward").fetchone():
            raise RuntimeError("A space cannot be used as the owner mount")
        return [dict(r) for r in db.execute("SELECT * FROM spaces ORDER BY agent")]


def child(root, sid):
    if not re.fullmatch("[a-f0-9]{32}", sid):
        raise Reject(404, "Space not found")
    folders = [base / "spaces" / sid for base in (root.config, root.data)]
    if any(p.resolve() != p for p in folders):
        raise RuntimeError("Unexpected space path")
    return Store(*folders)


def lookup(root, sid):
    with root.connection() as db:
        row = db.execute("SELECT agent FROM spaces WHERE id=?", (sid,)).fetchone()
    if not row:
        raise Reject(404, "Space not found")
    store = child(root, sid)
    with store.connection() as db:
        marker = db.execute("SELECT id,agent FROM steward").fetchone()
        if not marker or tuple(marker) != (sid, row[0]):
            raise RuntimeError("Space does not match registry")
    return store


def require_current(root):
    """Services attach only to a consistent installation."""
    def check(store):
        with store.connection() as db:
            if db.execute('PRAGMA user_version').fetchone()[0] != SCHEMA_VERSION:
                raise RuntimeError('Choose fresh or upgraded schema 22 stores before starting notebook services')

    check(root)
    for row in registry(root):
        check(lookup(root, row['id']))


def recover(root):
    for row in registry(root):
        store = lookup(root, row["id"])
        store.settings()
        store.start()


def create(root, agent, *, contact=None, cards=()):
    from . import foundations
    with root.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM spaces WHERE agent=?", (agent,)).fetchone():
            raise Reject(409, "Agent already has a space.")
        sid = uuid4().hex
        store = child(root, sid)
        store.data.mkdir(parents=True, exist_ok=False)
        store.start()
        with store.connection() as local:
            local.execute("INSERT INTO steward VALUES(1,?,?)", (sid, agent))
            local.execute("INSERT INTO identities(subject,label,aliases) VALUES(?,?,'[]')", (agent, agent))
            if contact:
                identify(local, contact)
            for card in cards:
                foundations.save(local, card)
        db.execute("INSERT INTO spaces VALUES(?,?)", (sid, agent))
    return {"id": sid, "agent": agent}


def agent_id(db):
    return db.execute("SELECT agent FROM steward").fetchone()[0]


def identities(db):
    return [dict(r, aliases=json.loads(r["aliases"])) for r in db.execute(
        "SELECT subject,label,aliases,version FROM identities ORDER BY subject")]


def identify(db, item):
    args = item.label, json.dumps(item.aliases), item.subject
    if item.previous:
        changed = db.execute("""UPDATE identities SET label=?,aliases=?,version=version+1
                                WHERE subject=? AND version=?""", (*args, item.previous))
    else:
        changed = db.execute("INSERT OR IGNORE INTO identities(label,aliases,subject) VALUES(?,?,?)", args)
    if not changed.rowcount:
        raise Reject(409, "Identity exists or changed. Refresh before editing.")
