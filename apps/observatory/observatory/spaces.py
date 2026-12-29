"""Owner-managed spaces. User-supplied names are never paths or credentials."""
import json
import re
import secrets
from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import Field, field_validator, model_validator

from . import library, rejections
from .policy import Candidate, Identifier, Sample, Score, Strict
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
    review: bool = False
    event_id: Identifier | None = None  # owner may reuse an original across dimensions
    stimulus: Literal['unknown', 'spontaneous', 'reminder', 'prompted'] = 'unknown'

    @model_validator(mode="before")
    @classmethod
    def legacy_scope(cls, data):
        if isinstance(data, dict) and data.get("synthetic") is True and "scope" not in data:
            data = dict(data)
            del data["synthetic"]
            data["scope"] = "synthetic"
            data.setdefault("review", True)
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


class Observation(Memory):
    """Trusted intake: upstream scorer supplies ratings, not a retention decision."""
    event_id: Identifier
    # Attested by the trusted capture adapter, never inferred from a quotation.
    source_kind: Literal['user', 'self', 'profile', 'retrieval', 'assistant', 'summary', 'reflection']
    authorized: bool
    veto: bool
    score: Score


def remember(store, key, item):
    """A direct owner report or pre-scored event. No model or network calls."""
    scored = isinstance(item, Observation)
    with store.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        card = library.target(db, key)
        if item.field not in library.FIELDS[card["kind"]] or item.experienced > now()[:10]:
            raise Reject(422, "Choose a valid field and a non-future memory date.")
        origin = "user" if card["kind"] == "person" else "self"
        if scored:
            if item.veto or not item.authorized:
                raise Reject(403, 'Not authorized for storage')
            if item.source_kind not in ('user', 'self'):
                # Recollection is not a new event. Reflections use source-bound readings instead.
                rejections.record(db, key, item)
                return dict(state='ignored', decision='DERIVED')
            if item.source_kind != origin:
                raise Reject(422, 'Report does not match the speaker on this card')
        candidate = Candidate(scope=item.scope, authorized=item.authorized if scored else True,
                              veto=item.veto if scored else False, case=None, origin=origin,
                              event_id=item.event_id or uuid4().hex,
                              candidate_id=f"card:{key}:{item.field}" if item.event_id else "memory")
        sample = Sample(evidence=item.text, mock_response=item.score.model_dump_json() if scored else "")
        job = Processor(store).submit(candidate, sample=sample, transaction=db, scored=scored,
                                      provenance=(item.experienced, item.stimulus) if item.event_id else None,
                                      verified=None if scored else Verified.REMEMBER)
        decision = db.execute("SELECT decision FROM jobs WHERE id=?", (job,)).fetchone()[0]
        if decision != "KEEP" or (scored and item.score.seed):
            return dict(job=job, decision=decision, state="unassigned")
        # Replays must not restore a withdrawn grant or create a second fact.
        grant = job if item.event_id else uuid4().hex
        prior = db.execute("SELECT id,state FROM readings WHERE grant_id=? ORDER BY id LIMIT 1", (grant,)).fetchone()
        if prior:
            if not db.execute("SELECT 1 FROM card_sources WHERE grant_id=?", (grant,)).fetchone():
                return dict(job=job, decision=decision, state="withdrawn")
            return dict(job=job, decision=decision, **prior)
        db.execute("""INSERT INTO card_sources(job_id,observer,subject,grant_id,destination,experienced)
                      VALUES(?,?,?,?,?,?)""", (job, card["observer"], card["subject"], grant, key, item.experienced))
        if item.stimulus != 'unknown':
            db.execute('UPDATE card_sources SET stimulus=? WHERE grant_id=?', (item.stimulus, grant))
        stamp = now()
        rid = db.execute("""INSERT INTO readings(card,grant_id,started,finished,model,state,field,value,basis,reason)
            VALUES(?,?,?,?,?,'pending',?,?,'stated','Direct report; preserve the full wording.')""",
            (key, grant, stamp, stamp, "scored quote" if scored else "owner quote", item.field, item.text)).lastrowid
        state = "pending" if item.review else library.incorporate(db, card, rid)
        return dict(id=rid, state=state, job=job, decision=decision)
