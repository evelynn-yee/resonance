"""The synthetic identity capability cannot read cards or write mappings."""
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from observatory import identities, identity_reader, spaces, storage


class Reader(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = storage.Store(Path(tmp.name) / "cfg", Path(tmp.name) / "data")
        root.start()
        self.sid = spaces.create(root, "observer")["id"]
        with spaces.lookup(root, self.sid).connection() as db:
            spaces.identify(db, spaces.Identity(subject="partner", label="Not exported", previous=0))
        self.query = {}
        for role, subject, kind in (("observer", "observer", "agent"), ("sender", "partner", "human")):
            account = identities.Account(harness="paper", instance="stage", kind=kind, external_id="id-" + role)
            self.query[role] = account.model_dump()
            identities.link(root, self.sid, identities.Link(subject=subject, account=account))
        self.grant = identity_reader.IdentityGrant(root, "paper", "stage")
        self.path = "/synthetic/v1/identity"
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=identity_reader.reader(self.grant)),
            base_url="http://fixture", headers={"Authorization": "Bearer " + self.grant.token,
                                               "Content-Type": "application/json"})
        self.addAsyncCleanup(self.client.aclose)

    async def test_match_or_null_no_contact_data_or_read_access(self):
        res = await self.client.post(self.path, json=self.query)
        self.assertEqual(res.headers["cache-control"], "no-store")
        self.assertEqual(set(res.json()), {"scope", "expiresAt", "match"})
        self.assertEqual(res.json()["match"], dict(space=self.sid, observer="observer", subject="partner"))
        self.assertEqual(res.json()["scope"], self.query)
        self.query["sender"]["external_id"] = "new"
        self.assertIsNone((await self.client.post(self.path, json=self.query)).json()["match"])
        for path in ("/synthetic/v2/active", "/api/v1/context", "/api/v1/spaces/resolve"):
            self.assertEqual((await self.client.post(path, json=self.query)).status_code, 404)

    async def test_opt_in_discord_sender_joins_existing_contact_only(self):
        root = self.grant.root
        observer = dict(self.query["observer"], harness="openclaw")
        profile = dict(self.query["sender"], harness="openclaw", external_id="111111111111111111")
        discord = dict(profile, harness="discord")
        for subject, account in (("observer", observer), ("partner", profile)):
            identities.link(root, self.sid, identities.Link(subject=subject, account=account))
        web = dict(observer=observer, sender=profile)
        chat = dict(observer=observer, sender=discord)
        scoped = identity_reader.IdentityGrant(root, "openclaw", "stage", human_sources={("discord", "stage")})
        self.assertIsNone(identity_reader.IdentityGrant(root, "openclaw", "stage").project(chat))
        self.assertIsNone(scoped.project(chat)["match"])
        identities.link(root, self.sid, identities.Link(subject="partner", account=discord))
        self.assertEqual(scoped.project(web)["match"]["subject"], "partner")
        self.assertEqual(scoped.project(chat)["match"], scoped.project(web)["match"])
        self.assertIsNone(scoped.project(dict(chat, observer=dict(observer, harness="discord"))))
        self.assertIsNone(scoped.project(dict(chat, sender=dict(discord, kind="agent"))))
        self.assertIsNone(scoped.project(dict(chat, sender=dict(discord, instance="other"))))

    async def test_deny_other_instances_prompt_text_and_invalid_grants(self):
        for item in (dict(self.query, sender=dict(self.query["sender"], instance="another")),
                     dict(self.query, observer=dict(self.query["observer"], harness="another")),
                     dict(self.query, prompt="no"), dict(self.query, sessionKey="no")):
            self.assertEqual((await self.client.post(self.path, json=item)).status_code, 403)
        for raw in (b"x" * 4097, b'{"sender":{},' + json.dumps(self.query).encode()[1:]):
            self.assertEqual((await self.client.post(self.path, content=raw)).status_code, 403)
        bad = await self.client.post(self.path, json=self.query, headers={"authorization": "Bearer wrong"})
        self.assertEqual(bad.status_code, 403)
        self.grant.token = None
        self.assertEqual((await self.client.post(self.path, json=self.query)).status_code, 403)
