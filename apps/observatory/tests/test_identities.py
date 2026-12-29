"""Owner API and harness-independent routing; no real account identifiers."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_foundation
from observatory import identities, spaces, storage
from observatory.verify import verify
from observatory.processor import Reject


def account(key, kind="human", harness="paper", instance="stage"):
    return dict(harness=harness, instance=instance, kind=kind, external_id=key)


class AccountRoutes(unittest.TestCase):
    start = test_foundation.Foundation.start
    stop = test_foundation.Foundation.stop
    request = test_foundation.Foundation.request
    base = "/api/v1/spaces"

    def setUp(self):
        test_foundation.Foundation.setUp(self)
        self.a = self.new("rook", "kit")
        self.b = self.new("owl", "bird")
        self.rook, self.owl = account("bot:1", "agent"), account("bot:2", "agent")
        self.kit = account("acct:One")
        self.link(self.a, "rook", self.rook)
        self.link(self.b, "owl", self.owl)

    def post(self, url, item, code=200):
        return self.request(url, "POST", item, code)

    def new(self, agent, subject):
        sid = self.post(self.base, dict(agent=agent))["id"]
        url = f"{self.base}/{sid}"
        self.post(url + "/identities", dict(subject=subject, label="Kit", aliases=["Finch"], previous=0))
        return url

    def link(self, url, subject, key, code=200):
        return self.post(url + "/links", dict(subject=subject, account=key), code)

    def resolve(self, sender, observer=None):
        return self.post(self.base + "/resolve", dict(observer=observer or self.rook, sender=sender))

    def test_multiple_harnesses_and_restart(self):
        other = account("p/102:abc", harness="theatre", instance="local-2")
        second = account("actor-9", "agent", harness="theatre")
        self.link(self.a, "rook", second)
        self.link(self.a, "kit", self.kit)
        self.link(self.a, "kit", other)
        expected = dict(space=self.a.split("/")[4], observer="rook", subject="kit")
        for key in (self.kit, other):
            for agent in (self.rook, second):
                self.assertEqual(self.resolve(key, agent), expected)
        self.post(self.a + "/identities", dict(subject="kit", label="New name", aliases=[], previous=1))
        self.stop(self.proc)
        self.start()
        self.assertEqual(self.resolve(other, second), expected)
        self.assertEqual(len(self.request(self.a + "/links")), 4)
        self.assertNotIn("acct:One", str(self.request(self.a + "/notebook")))
        self.assertNotIn("acct:One", str(self.request(self.base)))
        self.assertEqual(len(self.request(self.a + "/notebook")["people"]), 2)

    def test_observer_local_contact_and_agent_to_agent(self):
        self.link(self.a, "kit", self.kit)
        self.assertIsNone(self.resolve(self.kit, self.owl))
        self.link(self.b, "bird", self.kit)
        self.assertEqual(self.resolve(self.kit, self.owl)["subject"], "bird")
        self.assertEqual(self.resolve(self.kit)["subject"], "kit")
        self.assertIsNone(self.resolve(self.owl))
        self.post(self.a + "/identities", dict(subject="other-agent", label="Owl", previous=0))
        self.link(self.a, "other-agent", self.owl)
        self.assertEqual(self.resolve(self.owl)["subject"], "other-agent")
        self.assertIsNone(self.resolve(self.rook, self.owl))
        self.assertIsNone(self.resolve(self.rook))
        self.link(self.b, "owl", self.rook, 409)
        self.link(self.a, "other-agent", self.kit, 409)

    def test_exact_keys_no_implicit_link_or_search_by_alias(self):
        self.link(self.a, "kit", self.kit)
        for sender in (account("Finch"), account("Kit"), account("kit"), account("acct:one"),
                       dict(self.kit, harness="other"), dict(self.kit, instance="elsewhere"),
                       dict(self.kit, kind="agent")):
            self.assertIsNone(self.resolve(sender))
        self.assertIsNone(self.resolve(self.kit, account("rook", "agent")))
        self.link(self.a, "unknown", account("new"), 404)
        self.link(self.a, "rook", account("human"), 422)
        for bad in (dict(self.kit, kind="other"), dict(self.kit, token="never"), account(" x"),
                    account("a\nb"), account("x\u202ey"), account(""), account("x" * 201),
                    account("ok", harness="Bad Case"), account("ok", instance="")):
            self.link(self.a, "kit", bad, 422)
        self.post(self.base + "/resolve", dict(observer=self.kit, sender=self.owl), 422)
        self.request(self.a + "/links", "POST", dict(account=self.kit, subject="kit"), 403, header=False)
        self.assertEqual(len(self.request(self.a + "/links")), 2)

    def test_account_endpoints_are_not_ingest_or_reader_routes(self):
        for token in ("testing-credential-not-for-deployment", "unrelated-reader"):
            for path, method in ((self.a + "/links", "GET"), (self.a + "/links", "POST"),
                                 (self.a + "/links/remove", "POST"), (self.base + "/resolve", "POST")):
                req = Request(self.url + path, method=method,
                              headers={"Authorization": "Bearer " + token, "X-Observatory": "1"})
                with self.assertRaises(HTTPError) as error:
                    urlopen(req, timeout=5)
                self.assertEqual(error.exception.code, 401)
                error.exception.close()

    def test_conflicting_writes_and_stale_unlink(self):
        self.post(self.a + "/identities", dict(subject="rival", label="Kit", previous=0))
        root = storage.Store(self.config, self.data)
        sid = self.a.split("/")[4]

        def attempt(subject):
            try:
                return identities.link(root, sid, identities.Link(subject=subject, account=self.kit))
            except Reject as e:
                self.assertEqual(e.status, 409)
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, ("kit", "rival")))
        self.assertEqual(sum(bool(x) for x in outcomes), 1)
        subject = self.resolve(self.kit)["subject"]
        link = next(r for r in self.request(self.a + "/links") if r["subject"] == subject)
        self.assertEqual(link["account"], self.kit)
        remove = dict(id=link["id"], subject=subject)
        self.post(self.b + "/links/remove", remove, 409)
        self.post(self.a + "/links/remove", dict(remove, subject="rook"), 409)
        self.post(self.a + "/links/remove", remove)
        self.assertIsNone(self.resolve(self.kit))
        self.link(self.a, subject, self.kit)
        self.post(self.a + "/links/remove", remove, 409)
        self.assertEqual(self.resolve(self.kit)["subject"], subject)
        self.assertEqual(len(self.request(self.a + "/notebook")["people"]), 3)


class Migration(unittest.TestCase):
    def test_mismatched_backup_cannot_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = storage.Store(Path(tmp) / "c", Path(tmp) / "d")
            root.start()
            sid = spaces.create(root, "rook")["id"]
            store = spaces.lookup(root, sid)
            with store.connection() as db:
                spaces.identify(db, spaces.Identity(subject="kit", label="Kit", previous=0))
            pair = identities.Conversation(observer=account("bot", "agent"), sender=account("contact"))
            identities.link(root, sid, identities.Link(subject="rook", account=pair.observer))
            identities.link(root, sid, identities.Link(subject="kit", account=pair.sender))
            verify(root)
            with store.connection() as db:
                db.execute("DELETE FROM identities WHERE subject='kit'")
            self.assertIsNone(identities.resolve(root, pair))
            with self.assertRaisesRegex(RuntimeError, "External identity"):
                verify(root)

    def test_v11_no_link_backfill_or_card_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = storage.Store(Path(tmp) / "c", Path(tmp) / "d")
            with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:11]):
                root.start()
                sid = spaces.create(root, "rook")["id"]
                store = spaces.lookup(root, sid)
                with store.connection() as db:
                    spaces.identify(db, spaces.Identity(subject="kit", label="Kit", aliases=["Finch"], previous=0))
                    db.execute("INSERT INTO library VALUES(1,'rook','kit','person')")
                    cards = list(map(tuple, db.execute("SELECT * FROM library ORDER BY id")))
            root.start()
            spaces.recover(root)
            verify(root)
            self.assertEqual(identities.listing(root, sid), [])
            pair = identities.Conversation(observer=account("rook", "agent"), sender=account("kit"))
            self.assertIsNone(identities.resolve(root, pair))
            with store.connection() as db:
                self.assertEqual(cards, list(map(tuple, db.execute("SELECT * FROM archive_library ORDER BY id"))))
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 18)
