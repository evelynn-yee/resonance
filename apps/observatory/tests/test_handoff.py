import asyncio
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from observatory import handoff, library, spaces, storage


class Stage:
    def __init__(self, folder):
        root = storage.Store(folder / "config", folder / "data")
        root.start()
        self.root = root
        self.store = spaces.lookup(root, spaces.create(root, "rook")["id"])
        with self.store.connection() as db:
            for name in ("kit", "fern"):
                spaces.identify(db, spaces.Identity(subject=name, label=name.title(), previous=0))
            self.keys = {c["subject"]: c["id"] for c in library.snapshot(db)["cards"]
                         if c["kind"] == "person"}
        self.grant = handoff.Grant(self.store)
        self.add("Other-subject", "fern")
        self.add("Not-reviewed", approve=False)

    def add(self, text, name="kit", approve=True):
        item = spaces.Memory(synthetic=True, experienced=spaces.now()[:10], field="preferences", text=text)
        key = self.keys[name]
        rid = spaces.remember(self.store, key, item)["id"]
        if approve:
            with self.store.connection() as db:
                card = next(c for c in library.snapshot(db)["cards"] if c["id"] == key)
                previous = card["versions"].get("preferences", 0)
                library.edit(db, key, library.Edit(field="preferences", value=text, proposal=rid,
                                                   previous=previous))
        return rid

    def correct(self, rid, text):
        with self.store.connection() as db:
            row = db.execute("SELECT * FROM changes WHERE reading=? ORDER BY id DESC", (rid,)).fetchone()
            library.edit(db, row["card"], library.Edit(field="preferences", fact=row["fact"],
                                                       value=text, previous=row["id"]))

    def withdraw(self, rid):
        with self.store.connection() as db:
            db.execute("DELETE FROM card_sources WHERE grant_id=(SELECT grant_id FROM readings WHERE id=?)",
                       (rid,))


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stage = Stage(Path(tmp.name))
        self.grant = self.stage.grant
        self.transport = httpx.ASGITransport(app=handoff.reader(self.grant))
        self.headers = {"Authorization": "Bearer " + self.grant.token, "Content-Type": "application/json"}

    def read(self, scope=handoff.SCOPE, status=200, headers=None):
        body = scope if isinstance(scope, str) else json.dumps(scope)

        async def send():
            async with httpx.AsyncClient(transport=self.transport, base_url="http://test") as client:
                return await client.post("/synthetic/v1/read", content=body,
                                         headers=self.headers if headers is None else headers)

        res = asyncio.run(send())
        self.assertEqual(res.status_code, status)
        self.assertEqual(res.headers["cache-control"], "no-store")
        if status == 200:
            result = res.json()
            self.assertEqual(result["scope"], handoff.SCOPE)
            self.assertEqual(set(result), {"scope", "expiresAt", "cards"})
            return result["cards"]
        self.assertFalse(res.content)

    def test_review_correction_withdrawal_and_no_reuse(self):
        self.assertEqual(self.read(), {})
        rid = self.stage.add("First")
        self.assertEqual(self.read(), {"person": "First"})
        self.stage.correct(rid, "Second")
        self.assertEqual(self.read(), {"person": "Second"})
        self.stage.withdraw(rid)
        self.assertEqual(self.read(), {})
        self.grant.revoke()
        self.read(status=403)

    def test_exact_route_only(self):
        for key in handoff.SCOPE:
            with self.subTest(key=key):
                self.read({**handoff.SCOPE, key: "other"}, 403)
        for invalid in (list(map(list, handoff.SCOPE.items())), {}, "{", dict(handoff.SCOPE, prompt="never"), "x" * 1025,
                        '{"senderId":"other",' + json.dumps(handoff.SCOPE)[1:]):
            self.read(invalid, 403)
        self.read(status=403, headers={})
        self.read(status=403, headers=dict(self.headers, Authorization="Bearer not-this-grant"))
        self.grant.expires = handoff.millis()
        self.read(status=403)

    def test_ambiguity_and_identity_revision(self):
        self.stage.add("First")
        self.stage.add("Another")
        self.assertEqual(self.read(), {})
        with self.stage.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject="kit", label="Revised", previous=1))
        self.read(status=403)
