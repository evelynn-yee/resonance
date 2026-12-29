import asyncio
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from observatory import notebook, spaces
import synthetic_handoff as handoff


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stage = handoff.Stage(Path(tmp.name))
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
        rid = self.stage.submit("Second", replaces=rid)
        self.assertEqual(self.read(), {})  # Old source retired; no raw replacement before dreaming.
        self.stage.consolidate()
        self.assertEqual(self.read(), {"person": "Second"})
        self.stage.withdraw(rid)
        self.assertEqual(self.read(), {})
        self.grant.revoke()
        self.read(status=403)

    def test_recall_disabled_denies_an_existing_capability(self):
        self.stage.add("First")
        with self.stage.store.connection() as db:
            notebook.change(db, notebook.Control(action="hide", generation=0))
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
        self.stage.submit("Another")
        self.assertEqual(self.read(), {})  # The previous dream is stale.
        self.stage.consolidate()
        self.assertEqual(self.read(), {})
        with self.stage.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject="kit", label="Revised", previous=1))
        self.read(status=403)
