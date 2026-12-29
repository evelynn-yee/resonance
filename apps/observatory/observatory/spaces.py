"""Owner-managed spaces. User-supplied names are never paths or credentials."""
import json
import re
import secrets
from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, field_validator, model_validator

from . import library
from .policy import Candidate, Identifier, Sample, Strict
from .processor import Processor, Reject, Verified, now
from .storage import Store
from .timeline import Day

Label = Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[^\x00-\x1f\x7f]+$")]


class Agent(Strict):
    agent: Identifier


class Identity(Strict):
    subject: Identifier
    label: Label
    aliases: list[Label] = Field(default_factory=list, max_length=12)
    previous: int = Field(ge=0)

    @field_validator("aliases")
    @classmethod
    def distinct(cls, values):
        if len({v.casefold() for v in values}) != len(values):
            raise ValueError("Repeated alias")
        return values


class Memory(Strict):
    scope: Literal["synthetic", "personal"]
    field: Identifier
    experienced: Day
    text: library.Text

    @model_validator(mode="before")
    @classmethod
    def legacy_scope(cls, data):
        if isinstance(data, dict) and data.get("synthetic") is True and "scope" not in data:
            data = dict(data)
            del data["synthetic"]
            data["scope"] = "synthetic"
        return data

    @field_validator("experienced")
    @classmethod
    def real_day(cls, day):
        date.fromisoformat(day)
        return day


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


def recover(root):
    for row in registry(root):
        store = lookup(root, row["id"])
        store.settings()
        store.start()
        with store.connection() as db:
            # An offline restore must not re-enable a previously revoked reader.
            db.execute("UPDATE identities SET reader=NULL,expires=NULL WHERE reader IS NOT NULL")
            db.execute("UPDATE readings SET state='failed',error='interrupted',finished=? WHERE state='running'",
                       (now(),))


def create(root, agent):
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
            # Keep card IDs distinct across tabs/spaces, within JavaScript's safe integer range.
            local.execute("INSERT INTO library VALUES(?,?,?,'soul')",
                          (secrets.randbits(50) + 1, agent, agent))
        db.execute("INSERT INTO spaces VALUES(?,?)", (sid, agent))
    return {"id": sid, "agent": agent}


def agent_id(db):
    return db.execute("SELECT agent FROM steward").fetchone()[0]


def identities(db):
    return [dict(r, aliases=json.loads(r["aliases"])) for r in db.execute(
        "SELECT subject,label,aliases,version,expires FROM identities ORDER BY subject")]


def identify(db, item):
    agent = agent_id(db)
    args = item.label, json.dumps(item.aliases), item.subject
    if item.previous:
        changed = db.execute("""UPDATE identities SET label=?,aliases=?,version=version+1
                                WHERE subject=? AND version=?""", (*args, item.previous))
    else:
        changed = db.execute("INSERT OR IGNORE INTO identities(label,aliases,subject) VALUES(?,?,?)", args)
    if not changed.rowcount:
        raise Reject(409, "Identity exists or changed. Refresh before editing.")
    kinds = ("soul",) if agent == item.subject else ("person", "relationship")
    for kind in kinds:
        key = library.ensure(db, library.NewCard(observer=agent, subject=item.subject, kind=kind))
    return {"id": key}


def remember(store, key, item):
    """Owner attestation, not automatic retention or an agent write."""
    with store.connection() as db:
        card = library.target(db, key)
    if item.field not in library.FIELDS[card["kind"]] or item.experienced > now()[:10]:
        raise Reject(422, "Choose a valid field and a non-future memory date.")
    origin = "user" if card["kind"] == "person" else "self"
    candidate = Candidate(scope=item.scope, authorized=True, veto=False, case=None,
                          origin=origin, event_id=uuid4().hex, candidate_id="memory")
    job = Processor(store).submit(candidate, sample=Sample(evidence=item.text, mock_response=""),
                                  verified=Verified.REMEMBER)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        grant = uuid4().hex
        db.execute("""INSERT INTO card_sources(job_id,observer,subject,grant_id,destination,experienced)
                      VALUES(?,?,?,?,?,?)""", (job, card["observer"], card["subject"], grant, key, item.experienced))
        stamp = now()
        rid = db.execute("""INSERT INTO readings(card,grant_id,started,finished,model,state,field,value,basis,reason)
            VALUES(?,?,?,?,'owner quote','pending',?,?,'stated','Check this report before approval.')""",
                         (key, grant, stamp, stamp, item.field, item.text)).lastrowid
    return {"id": rid, "state": "pending"}
