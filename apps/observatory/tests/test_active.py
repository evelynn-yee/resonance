import asyncio
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from observatory import identities, notebook, spaces
import synthetic_active as active
from synthetic_handoff import Stage


class Active(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stage = Stage(Path(tmp.name))
        self.route = active.ROUTES[0]
        self.root = self.stage.root
        self.sid = spaces.registry(self.root)[0]["id"]
        pair = active.conversation(self.route)
        identities.link(self.root, self.sid, identities.Link(subject="rook", account=pair.observer))
        self.contact = identities.Link(subject="kit", account=pair.sender)
        self.key = identities.link(self.root, self.sid, self.contact)["id"]
        self.grant = active.ActiveGrant(self.root)
        self.transport = httpx.ASGITransport(app=active.reader(self.grant))

    def read(self, body, status=200, token=None):
        headers = {"authorization": "Bearer " + (token or self.grant.token), "content-type": "application/json"}

        async def send():
            async with httpx.AsyncClient(transport=self.transport, base_url="http://fixture") as client:
                return await client.post("/synthetic/v2/active", headers=headers,
                                         content=body if isinstance(body, str) else json.dumps(body))

        res = asyncio.run(send())
        self.assertEqual(res.status_code, status)
        self.assertEqual(res.headers["cache-control"], "no-store")
        if status == 200:
            self.assertEqual(res.json()["scope"], body)
            return res.json()
        self.assertFalse(res.content)

    def query(self):
        page = self.read(self.route)
        self.assertNotIn("cards", page)
        self.assertNotIn("Other-subject", json.dumps(page))
        return dict(self.route, revision=page["revision"], subjects=["kit"])

    def test_projection_rereads_reviewed_facts_and_does_not_export_another_person(self):
        query = self.query()
        empty = [{"id": "kit", "fields": {}}]
        self.assertEqual(self.read(query)["cards"], empty)
        rid = self.stage.add("First")
        self.assertEqual(self.read(query)["cards"], [{"id": "kit", "fields": {"person": "First"}}])
        rid = self.stage.add("Second", replaces=rid)
        self.assertEqual(self.read(query)["cards"][0]["fields"], {"person": "Second"})
        self.stage.withdraw(rid)
        self.assertEqual(self.read(query)["cards"], empty)
        self.stage.add("Multiple")
        self.stage.add("Different")
        self.assertEqual(self.read(query)["cards"], empty)

    def test_recall_disabled_denies_both_directory_and_selection(self):
        self.stage.add("Private")
        query = self.query()
        with self.stage.store.connection() as db:
            notebook.change(db, notebook.Control(action="hide", generation=0))
        self.read(self.route, 403)
        self.read(query, 403)

    def test_unlink_and_relink_never_restore_an_inflight_grant(self):
        query = self.query()
        identities.unlink(self.root, self.sid, identities.Unlink(subject="kit", id=self.key))
        self.read(query, 403)
        identities.link(self.root, self.sid, self.contact)
        self.read(query, 403)
        self.read(self.route, 403)
        self.assertIsNotNone(active.ActiveGrant(self.root).project(self.route))

    def test_reviewed_alias_changes_invalidate_selection(self):
        query = self.query()
        self.stage.add("Secret alias", field="aliases", hold=True)
        self.assertNotIn("Secret alias", json.dumps(self.read(self.route)))
        rid = self.stage.submit("Dove, Jay", field="aliases")
        self.assertNotIn("Dove", json.dumps(self.read(self.route)))
        self.stage.consolidate()
        self.read(query, 403)
        updated = self.query()
        row = next(r for r in self.read(self.route)["directory"] if r["id"] == "kit")
        self.assertEqual(row["aliases"], ["Dove", "Jay"])
        self.stage.withdraw(rid)
        self.read(updated, 403)
        self.assertNotIn("Dove", json.dumps(self.read(self.route)))
        with self.stage.store.connection() as db:
            spaces.identify(db, spaces.Identity(subject="kit", label="New", previous=1))
        self.read(query, 403)

    def test_no_unbound_routes_extra_fields_or_unselected_cards(self):
        query = self.query()
        for ids in ([], ["fern"], ["kit", "kit"], ["kit", "rook"], ["kit", "missing"], ["kit", {}]):
            self.read(dict(query, subjects=ids), 403)
        for body in (dict(query, text="prompt"), dict(query, revision="old"), active.ROUTES[3],
                     dict(self.route, senderId="fern"), "[1]", "x" * 1025,
                     '{"agentId":"rook",' + json.dumps(self.route)[1:]):
            self.read(body, 403)
        self.read(query, 403, token="other")
        self.grant.expires = active.millis()
        self.read(query, 403)
