"""Closed synthetic provider stubs only."""
import json
import unittest
from unittest.mock import patch

import test_card_pipeline
from observatory import card_models, library, llama, storage, understanding as u
from observatory.processor import Reject
from observatory.verify import verify

RESULT = dict(decision="suggest", hypothesis="May enjoy book arts.",
              reason="Both involve making printed objects.", citations=[1, 2])


class Understanding(unittest.TestCase):
    configure = test_card_pipeline.Pipeline.configure
    request = test_card_pipeline.Pipeline.request

    def setUp(self):
        test_card_pipeline.Pipeline.setUp(self)
        self.put("Woodcuts")
        self.put("Bookbinding")

    def put(self, value, fact=None, field="interests", **more):
        with self.store.connection() as db:
            card = self.card()
            item = library.Edit(field=field, value=value, fact=fact,
                                previous=card["versions"].get(field, 0), **more)
            library.edit(db, self.key, item)

    def card(self):
        with self.store.connection() as db:
            data = u.attach(db, library.snapshot(db))
        return next(c for c in data["cards"] if c["id"] == self.key)

    def info(self):
        return self.card()["timeline"]["interests"].get("understanding")

    def plan(self):
        return u.Request(field="interests", context=self.info()["context"], revision=self.item.revision)

    def send(self, result=RESULT):
        self.replies = [result]
        return u.run(self.store, self.key, self.plan())

    def review(self, uid, action="approve"):
        with self.store.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            u.review(db, self.key, uid, u.Review(action=action))

    def test_minimal_input_both_providers_and_review(self):
        self.put("Unrelated", field="context")
        self.put("Past", valid_until="2001-01-01")
        self.put("Upcoming", valid_from="9999-01-01")
        self.put("Woodcuts")
        card = self.card()
        for provider in ("openai", "llama"):
            self.configure(interpreter=provider)
            self.calls.clear()
            uid = self.send()["id"]
            self.assertEqual(len(self.calls), 1)
            url, _, body = self.calls[0]
            self.assertEqual(body["model"], "deep")
            payload = body["input"] if provider == "openai" else body["messages"][-1]["content"]
            self.assertEqual(json.loads(payload), dict(kind="person", field="interests", facts=[
                dict(number=1, value="Woodcuts"), dict(number=2, value="Bookbinding")]))
            info = self.info()
            self.assertEqual(info["pending"]["id"], uid)
            current = card["timeline"]["interests"]["current"]
            self.assertEqual(info["pending"]["citations"], [[f["id"] for f in g["facts"]] for g in current])
            with self.assertRaises(Reject):
                self.send()
            self.review(uid)
            with self.assertRaises(Reject):
                self.review(uid)
            self.store.start()
            self.assertEqual(self.info()["approved"]["id"], uid)
            self.assertEqual(self.card()["history"], card["history"])
            self.assertEqual(self.card()["timeline"]["interests"]["summary"], "Woodcuts · Bookbinding")
        other = self.send()["id"]
        self.review(other, "dismiss")
        self.assertEqual(self.info()["approved"]["id"], uid)
        self.review(uid, "retire")
        self.assertFalse(self.info()["approved"])

    def test_invalid_citations_skip_and_failure(self):
        for refs in ([], [1], [1, 1], [0, 1], [1, 3], [True, 2], ["1", 2]):
            with self.assertRaises(Reject):
                self.send(dict(RESULT, citations=refs))
        for invalid in (dict(RESULT, decision="skip"), dict(RESULT, hypothesis="none"),
                        dict(RESULT, extra=True), '{"decision":"suggest","decision":"skip"}'):
            with self.assertRaises(Reject):
                self.send(invalid)
        with patch.object(llama, "request_json", side_effect=llama.Failure("timeout")):
            with self.assertRaises(Reject):
                self.send()
        self.assertEqual(self.send(dict(RESULT, decision="skip", hypothesis="none", citations=[])),
                         {"state": "skipped"})
        self.assertIsNone(self.info()["pending"])

    def test_stale_scope_and_model_race(self):
        plan = self.plan()
        self.put("Marbling")
        with self.assertRaises(Reject):
            u.run(self.store, self.key, plan)
        self.assertFalse(self.calls)
        for change in (lambda: self.put("New fact"), lambda: self.configure(interpreter="llama")):
            with self.assertRaises(Reject):
                self.send(lambda: change() or RESULT)
            self.assertIsNone(self.info()["pending"])
        self.put("Contrary account", disputed=True)
        self.assertIsNone(self.info())

    def test_expiry_and_stale_review(self):
        self.put("Marbling", valid_until="2035-01-01")
        with patch.object(library, "now", return_value="2035-01-01"):
            self.review(self.send()["id"])
            pending = self.send()["id"]
        with patch.object(library, "now", return_value="2035-01-02"):
            self.assertIsNone(self.info()["approved"])
            self.assertIsNone(self.info()["pending"])
            with self.assertRaises(Reject):
                self.review(pending)

    def test_withdraw_during_request_and_hide_approved(self):
        with self.store.connection() as db:
            rid = db.execute("""INSERT INTO readings(card,grant_id,started,model,state,field,value,basis)
                VALUES(?,?,'9999-01-01','scripted','pending','interests','Prints','stated')""",
                (self.key, self.grant)).lastrowid
        self.put("Prints", proposal=rid)
        self.review(self.send()["id"])

        def withdraw():
            with self.store.connection() as db:
                db.execute("DELETE FROM card_sources WHERE grant_id=?", (self.grant,))
            return RESULT

        with self.assertRaises(Reject):
            self.send(withdraw)
        self.assertNotIn("book arts", json.dumps(self.card()))
        self.assertNotIn("Prints", json.dumps(self.card()))
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM understandings").fetchone()[0], 1)

    def test_single_source_cannot_corroborate_itself(self):
        groups = [dict(facts=[dict(reading=i)]) for i in (1, 2)]
        self.assertFalse(u.independent(groups, {1: "same", 2: "same"}))

    def test_upgrade_v8(self):
        old = storage.Store(self.store.config.parent/"c8", self.store.data.parent/"d8")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:8]):
            old.start()
            with old.connection() as db:
                key = library.ensure(db, library.NewCard(observer="bee", subject="bee", kind="soul"))
                db.execute("""INSERT INTO changes(card,field,value,author,created,recorded)
                            VALUES(?,'likes',?,'owner','2020-01-01','2020-01-01')""", (key, "Tea"))
        old.start()
        verify(old)
        with old.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM understandings").fetchone()[0], 0)
            self.assertEqual(library.snapshot(db)["cards"][0]["timeline"]["likes"]["summary"], "Tea")
