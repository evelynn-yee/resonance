"""Synthetic HTTP, migration, clock and model-boundary tests."""
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import test_foundation
from observatory import (card_models, context, interpret, library, relationship, spaces,
                         storage, understanding)
from observatory.processor import Reject
from observatory.verify import verify


def day(age=0):
    return (date.fromisoformat(spaces.now()[:10]) - timedelta(days=age)).isoformat()


def person(name="kit"):
    return dict(subject=name, label="Kit", aliases=["Finch"], previous=0)


def memory(text, field="trust", age=30):
    return dict(synthetic=True, field=field, experienced=day(age), text=text)


QUERY = dict(subject="kit", purpose="private_reply")


class Web(unittest.TestCase):
    start = test_foundation.Foundation.start
    stop = test_foundation.Foundation.stop
    request = test_foundation.Foundation.request
    base = "/api/v1/spaces"

    def setUp(self):
        test_foundation.Foundation.setUp(self)
        self.a, self.b = [self.new(name) for name in ("rook", "owl")]
        self.ca, self.cb = [self.post(path + "/identities", person())["id"] for path in (self.a, self.b)]
        self.rel = self.a + "/" + str(self.ca)

    def post(self, path, item, code=200):
        return self.request(path, "POST", item, code)

    def new(self, agent):
        return self.base + "/" + self.post(self.base, dict(agent=agent))["id"] + "/cards"

    def bearer(self, token, body=QUERY, code=200, path="/api/v1/context"):
        req = Request(self.url + path, json.dumps(body).encode() if body is not None else None,
                      headers={"Content-Type": "application/json", "Authorization": "Bearer " + token,
                               "X-Observatory": "1"})
        try:
            res = urlopen(req, timeout=5)
        except HTTPError as exc:
            res = exc
        with res:
            self.assertEqual(res.status, code)
            if code == 200:
                self.assertEqual(res.headers["Cache-Control"], "no-store")
                return json.load(res)

    def approve(self, path, item):
        rid = self.post(path + "/memory", item)["id"]
        self.post(path + "/edit", dict(field=item["field"], proposal=rid, value=item["text"], previous=0))

    def test_identity_is_not_a_label_or_alias(self):
        self.post(self.base, dict(agent="rook"), 409)
        self.post(self.base, dict(agent="../not-a-path"), 422)
        self.post(self.a + "/identities", person("rook"), 409)
        self.post(self.a + "/identities", person("second"))
        self.post(self.a + "/identities", dict(person(), previous=1, label="Bird"))
        self.post(self.a + "/identities", dict(person(), previous=1, label="Stale"), 409)
        data = self.request(self.a)
        self.assertEqual(len(data["cards"]), 5)
        self.assertEqual(sum(c["kind"] == "soul" for c in data["cards"]), 1)
        self.assertEqual(data["cards"][2]["id"], self.ca)
        self.assertNotIn("Bird", json.dumps(self.request(self.b)))
        self.assertNotIn("Bird", json.dumps(self.request(self.base)))
        self.assertNotIn("Bird", json.dumps(self.request("/api/v1/cards")))

    def test_direction_settings_and_restart(self):
        self.post(self.rel + "/edit", dict(field="trust", value="No source", previous=0), 422)
        self.post(self.rel + "/memory", memory("Future", age=-1), 422)
        self.post(self.rel + "/memory", dict(memory("Test"), synthetic=False), 422)
        self.post(self.rel + "/memory", dict(memory("Test"), observer="owl"), 422)
        self.post(self.b + "/" + str(self.ca) + "/memory", memory("Wrong tab"), 404)
        self.approve(self.rel, memory("Private to rook"))
        data = self.request(self.a)
        grant = data["sources"][0]["grant_id"]
        for path, key in ((self.b, self.cb), (self.a, data["cards"][1]["id"])):
            self.post(path + "/" + str(key) + "/route", dict(grant=grant, revision=None), 409)
            self.post(path + "/" + str(key) + "/withdraw/" + grant, {}, 409)
        role = dict(provider="llama", model="only-rook")
        self.post(self.a + "/models", dict(revision=data["pipeline"]["revision"],
                                            roles=dict(router=role, interpreter=role)))
        self.stop(self.proc)
        self.start()
        for marker in ("only-rook", "Private to rook"):
            self.assertIn(marker, json.dumps(self.request(self.a)))
            for path in (self.b, "/api/v1/cards", "/api/v1/records"):
                self.assertNotIn(marker, json.dumps(self.request(path)))

    def test_read_capability_is_not_owner_or_ingest(self):
        self.request(self.rel + "/access", "POST", dict(action="issue"), 403, header=False)
        self.post("/api/v1/context", QUERY, 401)
        self.bearer("testing-credential-not-for-deployment", code=401)
        self.post(self.a + "/identities", person("second"))
        self.approve(self.rel, memory("Prefer quiet", "boundaries"))
        self.approve(self.rel, memory("Only for focus"))
        self.approve(self.b + "/" + str(self.cb), memory("Other observer"))
        self.post(self.rel + "/memory", memory("Unreviewed"))
        grant = self.post(self.rel + "/access", dict(action="issue"))["token"]
        self.bearer(grant, None, 401, self.a)
        self.bearer(grant, {}, 401, self.rel + "/memory")
        self.bearer(grant, dict(QUERY, subject="second"), 401)
        self.bearer(grant, dict(QUERY, subject="Finch"), 401)
        self.bearer(grant, dict(QUERY, purpose="group"), 422)
        self.bearer(grant, dict(QUERY, observer="owl"), 422)
        self.bearer(grant, dict(QUERY, focus="aliases"), 422)
        self.bearer(self.b.split("/")[4] + grant[32:], code=401)
        self.assertNotIn("Only for focus", json.dumps(self.bearer(grant)))
        q = dict(QUERY, focus="trust")
        result = self.bearer(grant, q)
        self.assertEqual(result, self.post(self.a + "/preview", q))
        self.assertEqual([r["value"] for r in result["reports"]], ["Prefer quiet", "Only for focus"])
        self.assertNotIn(grant, json.dumps(self.request(self.a)))
        grant2 = self.post(self.rel + "/access", dict(action="issue"))["token"]
        self.bearer(grant, code=401)
        self.post(self.rel + "/access", dict(action="revoke"))
        self.bearer(grant2, code=401)

    def test_reverse_pair_and_sibling_cards_never_enter_context(self):
        other = self.new("kit")
        reverse = self.post(other + "/identities", person("rook"))["id"]
        self.approve(other + "/" + str(reverse), memory("Reverse trust", "trust"))
        soul, who, _ = self.request(self.a)["cards"]
        self.approve(self.a + "/" + str(soul["id"]), memory("Only my own", "values"))
        self.approve(self.a + "/" + str(who["id"]), memory("Only this person", "interests"))
        with self.subTest("all relationship dimensions"):
            for field in ("trust", "comfort", "affection", "admiration", "playfulness",
                          "mutual_influence", "tension", "boundaries", "shared_history"):
                self.approve(self.rel, memory("Local " + field, field))
        token = self.post(self.rel + "/access", dict(action="issue"))["token"]
        self.bearer(token, dict(QUERY, subject="rook"), 401)
        result = self.bearer(token, dict(QUERY, focus="trust"))
        self.assertEqual([x["value"] for x in result["reports"]], ["Local boundaries", "Local trust"])
        self.assertFalse(result["interpretations"])
        self.stop(self.proc)
        self.start()
        self.bearer(token, code=401)

    def test_both_lenses_no_feedback_and_withdrawal(self):
        for lens, ages, fields in [("enduring", (60, 20), ("trust", "comfort")),
                                   ("atmosphere", (2, 0), ("tension", "affection"))]:
            for text, age, field in zip(sorted(relationship.EXAMPLES[lens][0]), ages, fields):
                self.approve(self.rel, memory(text, field, age))
            card = self.request(self.a)["cards"][2]
            info = card["lenses"][lens]["understanding"]
            req = dict(field=lens, context=info["context"], revision=None)
            draft = self.post(self.rel + "/understand", req)
            self.post(self.rel + "/understand", req, 409)
            self.assertNotIn(lens, self.post(self.a + "/preview", QUERY)["interpretations"])
            self.post(self.rel + "/understand/" + str(draft["id"]), dict(action="approve"))
        token = self.post(self.rel + "/access", dict(action="issue"))["token"]
        result = self.bearer(token)
        self.assertEqual(set(result["interpretations"]), set(relationship.LENSES))
        self.assertEqual(result["reports"], [])
        self.assertNotIn("relieved", json.dumps(result))
        data = self.request(self.a)
        self.assertEqual(len(data["cards"][2]["history"]), 4)
        self.post(self.rel + "/withdraw/" + data["sources"][0]["grant_id"], {})
        self.assertEqual(list(self.bearer(token)["interpretations"]), ["enduring"])


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.root = storage.Store(self.path/"config", self.path/"data")
        self.root.start()
        self.sid = spaces.create(self.root, "rook")["id"]
        self.store = spaces.lookup(self.root, self.sid)
        with self.store.connection() as db:
            self.key = spaces.identify(db, spaces.Identity(**person()))["id"]

    def card(self, today=None):
        with self.store.connection() as db, patch.object(library, "now", return_value=today or day()):
            return understanding.attach(db, library.snapshot(db))["cards"][2]

    def add(self, text, age, field="trust", **kw):
        rid = spaces.remember(self.store, self.key, spaces.Memory(**memory(text, field, age)))["id"]
        prev = self.card()["versions"].get(field, 0)
        with self.store.connection() as db:
            library.edit(db, self.key, library.Edit(field=field, value=text, proposal=rid, previous=prev, **kw))

    def test_boundary_backfill_disputes_and_deduplication(self):
        for age in (14, 13, 0):
            self.add("Entry " + str(age), age)
        self.add("Entry 0", 0)
        self.add("Expired", 1, valid_until=day(1))
        self.add("Future", 1, valid_from=day(-5))
        now = self.card()["lenses"]
        self.assertNotIn("understanding", now["enduring"])
        self.assertEqual(len(now["atmosphere"]["current"]), 2)
        tomorrow = self.card(day(-1))["lenses"]
        self.assertNotIn("understanding", tomorrow["atmosphere"])
        self.assertIn("understanding", tomorrow["enduring"])
        self.add("Mixed", 1, disputed=True)
        self.assertTrue(self.card()["lenses"]["atmosphere"]["blocked"])
        self.assertNotIn("understanding", self.card()["lenses"]["atmosphere"])

    def test_storage_boundary_and_expired_reader(self):
        with self.store.connection() as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO library(observer,subject,kind) VALUES('owl','kit','person')")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO changes(card,field,author,created) VALUES(?,'trust','owner','now')",
                           (self.key,))
            token = context.access(db, self.key, "issue")["token"]
        with patch.object(context, "now", return_value=day(-2)), self.assertRaises(Reject):
            context.read(self.root, "Bearer " + token, context.Query(**QUERY))

    def test_upgrade_does_not_assign_legacy_data(self):
        old = storage.Store(self.path/"old-c", self.path/"old-d")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:9]):
            old.start()
            with old.connection() as db:
                key = library.ensure(db, library.NewCard(observer="rook", subject="rook", kind="soul"))
                library.edit(db, key, library.Edit(field="likes", previous=0, value="Legacy"))
        old.start()
        self.assertFalse(spaces.registry(old))
        local = spaces.lookup(old, spaces.create(old, "rook")["id"])
        with old.connection() as db, local.connection() as fresh:
            self.assertIn("Legacy", json.dumps(library.snapshot(db)))
            self.assertNotIn("Legacy", json.dumps(library.snapshot(fresh)))
        verify(old)

    def test_restore_and_missing_or_swapped_store(self):
        self.add("Still there", 2)
        restored = storage.Store(self.path/"copy-config", self.path/"copy-data")
        shutil.copytree(self.root.config, restored.config)
        shutil.copytree(self.root.data, restored.data)
        verify(restored)
        spaces.recover(restored)
        copy = spaces.lookup(restored, self.sid)
        with copy.connection() as db:
            self.assertIn("Still there", json.dumps(library.snapshot(db)))
            db.execute("UPDATE steward SET agent='swapped'")
        with self.assertRaises(RuntimeError):
            verify(restored)
        copy.db.rename(copy.data/"missing.db")
        with self.assertRaises(sqlite3.Error):
            spaces.recover(restored)
        self.assertFalse(copy.db.exists())

    def test_live_shape_race_and_no_recursive_evidence(self):
        self.add("I could say no.", 28)
        self.add("I felt heard.", 31, "comfort")
        self.add("Current tension", 0, "tension")
        self.enterContext(patch.dict(os.environ, LLAMA_ORIGIN="http://llama.invalid"))
        role = card_models.Role(provider="llama", model="deep")
        with self.store.connection() as db:
            card_models.configure(db, card_models.Configure(revision=card_models.settings(db)["revision"],
                                  roles=card_models.Pair(router=role, interpreter=role)))
            rev = card_models.settings(db)["revision"]
        info = self.card()["lenses"]["enduring"]["understanding"]
        req = understanding.Request(field="enduring", context=info["context"], revision=rev)
        def generate(model, prompt, payload, schema):
            self.assertEqual(model, role)
            self.assertNotIn("Current tension", json.dumps(payload))
            self.assertNotIn("Old interpretation", json.dumps(payload))
            self.assertEqual(set(payload["facts"][0]), {"value", "number", "dimension", "experienced"})
            return json.dumps(dict(decision="suggest", hypothesis="Old interpretation",
                                   reason="Two experiences", citations=[1, 2]))
        with patch.object(card_models, "generate", side_effect=generate):
            uid = understanding.run(self.store, self.key, req)["id"]
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action="approve"))
        def race(*args):
            self.add("New evidence", 40)
            return generate(*args)
        with patch.object(card_models, "generate", side_effect=race), self.assertRaises(Reject):
            understanding.run(self.store, self.key, req)
        self.assertNotIn("Old interpretation", json.dumps(self.card()))

    def test_withdrawing_later_counterexample_never_restores_old_approval(self):
        for lens in relationship.LENSES:
            age = 40 if lens == "enduring" else 1
            for index, value in enumerate(relationship.EXAMPLES[lens][0]):
                self.add(value, age + index)
            info = self.card()["lenses"][lens]["understanding"]
            req = understanding.Request(field=lens, context=info["context"], revision=None)
            uid = understanding.run(self.store, self.key, req)["id"]
            with self.store.connection() as db:
                understanding.review(db, self.key, uid, understanding.Review(action="approve"))
            self.assertIsNotNone(self.card()["lenses"][lens]["understanding"]["approved"])
            self.add("I was uneasy", age, "tension")
            with self.store.connection() as db:
                grant = library.sources(db)[0]["grant_id"]
                db.execute("DELETE FROM card_sources WHERE grant_id=?", (grant,))
            self.assertIsNone(self.card()["lenses"][lens]["understanding"]["approved"])
            with self.assertRaises(Reject):
                understanding.run(self.store, self.key, req)

    def test_tentative_and_repeated_readings_cannot_support_a_bond(self):
        self.add("One experience", 30)
        with self.store.connection() as db:
            grant = library.sources(db)[0]["grant_id"]
            rid = db.execute("""INSERT INTO readings(card,grant_id,started,model,state,field,value,basis)
                                VALUES(?,?,'2099','fixture','pending','comfort','Same event','observed')""",
                             (self.key, grant)).lastrowid
            library.edit(db, self.key, library.Edit(field="comfort", previous=0, proposal=rid, value="Same event"))
        self.add("Guess", 50, "affection")
        with self.store.connection() as db:
            db.execute("UPDATE readings SET basis='inferred' WHERE field='affection'")
            result = context.project(db, context.Query(**QUERY, focus="affection"))
            self.assertFalse(result["reports"])
        view = self.card()["lenses"]["enduring"]
        self.assertEqual(len(view["current"]), 1)
        self.assertNotIn("understanding", view)

    def test_atmosphere_expires_without_losing_history_or_promoting_to_bond(self):
        for age, text in zip((13, 2), relationship.EXAMPLES["atmosphere"][0]):
            self.add(text, age)
        info = self.card()["lenses"]["atmosphere"]["understanding"]
        req = understanding.Request(field="atmosphere", context=info["context"], revision=None)
        uid = understanding.run(self.store, self.key, req)["id"]
        with self.store.connection() as db:
            understanding.review(db, self.key, uid, understanding.Review(action="approve"))
        with patch.object(library, "now", return_value=day(-15)), self.store.connection() as db:
            self.assertFalse(context.project(db, context.Query(**QUERY))["interpretations"])
            self.assertEqual(len(library.snapshot(db)["cards"][2]["history"]), 2)
            with self.assertRaises(Reject):
                understanding.review(db, self.key, uid, understanding.Review(action="retire"))

    def test_first_person_prompt_and_same_day_evidence(self):
        self.add("A", 33)
        self.add("B", 33)
        self.assertNotIn("understanding", self.card()["lenses"]["enduring"])
        role = card_models.Role(provider="llama", model="local")
        reply = json.dumps(dict(field="trust", value="A", basis="observed", reason="Explicit."))
        with patch.object(card_models, "generate", return_value=reply) as call:
            interpret.interpret(role, "relationship", "A", self_report=True)
            self.assertIn("first person is the observer", call.call_args.args[1])
