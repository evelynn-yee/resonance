"""Disposable one-field rehearsal. No issue/write routes, no production mount."""
import secrets

from observatory import spaces, storage
from observatory.handoff import millis
from observatory.private_reader import private_reader
from synthetic_memory import Notebook, reviewed

# Independent of the client and deliberately not configurable in this pilot.
# The host must separately establish the audience. A scope is not proof.
SCOPE = dict(agentId="rook", sessionKey="agent:rook:invented:direct:kit",
             sessionId="00000000-0000-4000-8000-000000000001", channel="invented",
             messageProvider="invented", accountId="paper-stage", channelId="kit",
             chatId="kit", senderId="kit", modelProviderId="fixture-only",
             modelId="no-inference", purpose="synthetic_request_v1")


def identity(db):
    row = db.execute("""SELECT steward.id, identities.version FROM steward, identities, notebook
                        WHERE steward.agent=? AND identities.subject=? AND notebook.recall=1""",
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

    def project(self, query):
        if query != SCOPE:
            return None
        with self.store.connection() as db:
            db.execute("BEGIN")
            if self.binding != identity(db):
                return None
            value = reviewed(db, "kit", "person").get("preferences")
        return dict(scope=SCOPE, expiresAt=min(millis() + 1000, self.expires),
                    cards={"person": value} if value else {})


def reader(grant):
    return private_reader(grant, "/synthetic/v1/read", 1024)


class Stage(Notebook):
    def __init__(self, folder):
        self.root = storage.Store(folder / "config", folder / "data")
        self.root.start()
        super().__init__(spaces.lookup(self.root, spaces.create(self.root, "rook")["id"]))
        with self.store.connection() as db:
            for name in ("kit", "fern"):
                spaces.identify(db, spaces.Identity(subject=name, label=name.title(), previous=0))
        self.grant = Grant(self.store)
        self.add("Other-subject", "fern")
        self.add("Not-reviewed", hold=True)
