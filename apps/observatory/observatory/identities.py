"""Harness-independent account routing. No name matching, memory reads or implicit links."""
import hashlib
import json
import sqlite3
import unicodedata
from dataclasses import dataclass
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import spaces
from .policy import Identifier
from .processor import Reject


class Exact(BaseModel):
    # IDs are opaque. Never trim or case-fold them, including in nested keys.
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Account(Exact):
    harness: Annotated[str, Field(pattern=r"^[a-z][a-z0-9._-]{0,47}$")]
    instance: Identifier
    kind: Literal["human", "agent"]
    external_id: Annotated[str, Field(min_length=1, max_length=200)]

    @field_validator("external_id")
    @classmethod
    def printable(cls, value):
        if value != value.strip() or any(unicodedata.category(c)[0] == "C" or c in "\u2028\u2029" for c in value):
            raise ValueError("Use an exact printable account ID")
        return value

    def key(self):
        return self.harness, self.instance, self.kind, self.external_id


class Link(Exact):
    subject: Identifier
    account: Account


class Unlink(Exact):
    subject: Identifier
    id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class Conversation(Exact):
    observer: Account
    sender: Account

    @model_validator(mode="after")
    def responding_agent(self):
        if self.observer.kind != "agent":
            raise ValueError("Only an agent can select a space")
        return self


@dataclass(frozen=True)
class Resolution:
    space: str
    observer: str
    subject: str
    # Opaque link incarnations for in-flight reads, never exposed to the model.
    links: tuple[str, str]

    def capture_binding(self, generation: int) -> str:
        # Correlation only, not a credential. Both immutable random link IDs
        # change on replacement, even when the public resolution is identical.
        parts = ['capture-v1', self.space, self.observer, self.subject, *self.links, generation]
        return hashlib.sha256(json.dumps(parts, separators=(',', ':')).encode()).hexdigest()

    def public(self):
        return dict(space=self.space, observer=self.observer, subject=self.subject)


def listing(root, sid):
    with root.connection() as db:
        rows = db.execute("""SELECT id,subject,harness,instance,kind,external_id FROM external_links
                             WHERE space=? ORDER BY subject,harness,instance,kind,external_id""", (sid,))
        return [dict(id=r[0], subject=r[1], account={k: r[k] for k in Account.model_fields}) for r in rows]


def link(root, sid, item):
    # Space and subject IDs are immutable. Names and aliases have no role here.
    store = spaces.lookup(root, sid)
    with store.connection() as local:
        if not local.execute("SELECT 1 FROM identities WHERE subject=?", (item.subject,)).fetchone():
            raise Reject(404, "Unknown local identity.")
        own = spaces.agent_id(local) == item.subject
    if own and item.account.kind != "agent":
        raise Reject(422, "A space can only be linked to an agent account.")
    key = uuid4().hex
    with root.connection() as db:
        try:
            db.execute("""INSERT INTO external_links(id,space,subject,is_self,harness,instance,kind,external_id)
                          VALUES(?,?,?,?,?,?,?,?)""", (key, sid, item.subject, own, *item.account.key()))
        except sqlite3.IntegrityError:
            raise Reject(409, "Account already linked. Unlink the existing mapping first.") from None
    return {"id": key}


def unlink(root, sid, item):
    # A stale tab cannot delete a replacement, even if it uses the same key.
    with root.connection() as db:
        changed = db.execute("DELETE FROM external_links WHERE space=? AND subject=? AND id=?",
                             (sid, item.subject, item.id))
        if not changed.rowcount:
            raise Reject(409, "Link changed or missing. Refresh before editing.")
    return {"id": item.id}


def resolve(root, pair: Conversation) -> Resolution | None:
    """Resolve both endpoints in one registry snapshot. Unknown means no match."""
    with root.connection() as db:
        row = db.execute("""SELECT a.space,s.agent,b.subject,a.id,b.id FROM external_links a
            JOIN spaces s ON s.id=a.space AND s.agent=a.subject
            JOIN external_links b ON b.space=a.space AND b.subject!=s.agent
            WHERE a.is_self=1 AND (a.harness,a.instance,a.kind,a.external_id)=(?,?,?,?)
            AND b.is_self=0 AND (b.harness,b.instance,b.kind,b.external_id)=(?,?,?,?)""",
                         (*pair.observer.key(), *pair.sender.key())).fetchone()
    if not row:
        return None
    space, observer, subject, first, second = row
    with spaces.lookup(root, space).connection() as local:
        if not local.execute("SELECT 1 FROM identities WHERE subject=?", (subject,)).fetchone():
            return None
    return Resolution(space, observer, subject, (first, second))
