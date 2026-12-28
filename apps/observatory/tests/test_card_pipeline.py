"""Synthetic, offline card routing. Both wire formats terminate at a stub."""
import json
import os
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

from observatory import card_models, interpret, library, llama, storage
from observatory.card_demo import retain
from observatory.processor import Processor, Reject
from observatory.verify import verify

LOCAL = "http://llama.invalid:8080"
ESCALATE = dict(route="escalate", field="none", value="none")
PROPOSE = dict(route="propose", field="preferred_name", value="Kit")
ANSWER = dict(field="preferred_name", value="Kit", basis="stated", reason="Explicit request")


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = storage.Store(Path(tmp.name)/"config", Path(tmp.name)/"data")
        self.store.start()
        self.text = "Call me Kit."
        self.job = retain(Processor(self.store), "synthetic-event", self.text)
        with self.store.connection() as db:
            self.key = library.ensure(db, library.NewCard(observer="observer-id", subject="subject-id",
                                                          kind="person"))
            library.bind(db, self.key, self.job)
            self.grant = library.sources(db)[0]["grant_id"]
        self.enterContext(patch.dict(os.environ, LLAMA_ORIGIN=LOCAL, LLAMA_KEY_ORIGIN=LOCAL,
                                     LLAMA_KEY="local-only", ENABLE_OPENAI="yes", OPENAI_API_KEY="cloud-only"))
        self.calls = []
        self.replies = []
        self.enterContext(patch.object(llama, "request_json", self.request))
        self.configure()

    def request(self, url, headers, body, timeout):
        self.calls.append((url, headers, body))
        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply()
        raw = reply if isinstance(reply, str) else json.dumps(reply)
        if url.startswith(LOCAL):
            return dict(model=body["model"], choices=[dict(message=dict(content=raw), finish_reason="stop")])
        return dict(model=body["model"]+"-2025-01-01", status="completed", output=[
            dict(type="message", role="assistant", content=[dict(type="output_text", text=raw)])])

    def configure(self, router="llama", interpreter="openai"):
        roles = dict(router=dict(provider=router, model="quick"), interpreter=dict(provider=interpreter, model="deep"))
        with self.store.connection() as db:
            revision = card_models.settings(db)["revision"]
            card_models.configure(db, card_models.Configure(roles=roles, revision=revision))
            self.item = interpret.Run(grant=self.grant, revision=card_models.settings(db)["revision"])

    def read(self, *replies):
        self.calls.clear()
        self.replies = list(replies)
        result = interpret.run(self.store, self.key, self.item, tiered=True)
        with self.store.connection() as db:
            data = library.snapshot(db)
        self.assertFalse(any(c["entries"] for c in data["cards"]))
        self.assertNotIn("cloud-only", json.dumps(data))
        self.assertEqual(result["id"], data["runs"][0]["id"])
        return data["runs"][0]

    def test_all_pairs_and_minimal_context(self):
        for pair in product(["llama", "openai"], repeat=2):
            with self.subTest(pair=pair):
                self.configure(*pair)
                row = self.read(ESCALATE, ANSWER)
                self.assertEqual((row["state"], row["route"], row["value"]), ("pending", "escalate", "Kit"))
                self.assertEqual(row["router"], pair[0] + ": quick")
                self.assertEqual(row["model"], pair[1] + ": deep")
                self.assertEqual(len(self.calls), 2)
                for i, (url, headers, body) in enumerate(self.calls):
                    self.assertEqual(body["model"], ["quick", "deep"][i])
                    expected = dict(observation=self.text)
                    if not i:
                        expected["target"] = "person"
                    if pair[i] == "llama":
                        self.assertEqual(url, LOCAL + "/v1/chat/completions")
                        self.assertEqual(headers["Authorization"], "Bearer local-only")
                        self.assertEqual(json.loads(body["messages"][1]["content"]), expected)
                        self.assertTrue(body["response_format"]["json_schema"]["strict"])
                    else:
                        self.assertEqual(url, "https://api.openai.com/v1/responses")
                        self.assertEqual(headers["Authorization"], "Bearer cloud-only")
                        self.assertFalse(body["store"])
                        self.assertTrue(body["text"]["format"]["strict"])
                        self.assertEqual(json.loads(body["input"]), expected)
                    self.assertNotIn("observer-id", json.dumps(body))
                    self.assertNotIn(self.grant, json.dumps(body))
        self.store.start()
        verify(self.store)

    def test_short_circuits(self):
        for route, state in [("skip", "skipped"), ("human", "human"), ("propose", "pending")]:
            row = self.read(PROPOSE if route == "propose" else dict(ESCALATE, route=route))
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(row["state"], state)
            if route == "human":
                self.assertIsNone(row["value"])
                with self.store.connection() as db:
                    with self.assertRaises(Reject):
                        library.pending(db, self.key, row["id"])
                    library.pending(db, self.key, row["id"], dismiss=True)

    def test_bad_decisions_never_forward(self):
        for reply in [dict(PROPOSE, value="made-up"), dict(PROPOSE, field="role"),
                      dict(PROPOSE, value="none"), dict(ESCALATE, value="Kit"),
                      dict(ESCALATE, model="different"), '{"route":"human","route":"escalate","field":"none","value":"none"}']:
            self.assertEqual(self.read(reply)["error"], "invalid-output")
            self.assertEqual(len(self.calls), 1)
        for value in ("none", "None", "invented"):
            self.assertEqual(self.read(ESCALATE, dict(ANSWER, value=value))["state"], "failed")
        with self.store.connection() as db:
            self.key = library.ensure(db, library.NewCard(observer="observer-id", subject="subject-id",
                                                          kind="relationship"))
        self.assertEqual(self.read(PROPOSE)["state"], "failed")

    def test_changed_while_running(self):
        def pause():
            with self.store.connection() as db:
                db.execute("UPDATE runtime SET paused='operator'")
            return ESCALATE
        def swap():
            self.configure("openai", "llama")
            return ESCALATE
        def withdraw():
            with self.store.connection() as db:
                db.execute("DELETE FROM card_sources")
            return ESCALATE
        self.assertEqual(self.read(swap)["state"], "failed")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.read(pause)["state"], "failed")
        self.assertEqual(len(self.calls), 1)
        with self.store.connection() as db:
            db.execute("UPDATE runtime SET paused=NULL")
        self.assertEqual(self.read(withdraw)["state"], "unavailable")
        self.assertEqual(len(self.calls), 1)

    def test_credential_gate_and_transport_failure(self):
        with patch.dict(os.environ, ENABLE_OPENAI="no"):
            with self.assertRaises(Reject):
                self.read(ESCALATE)
            self.assertFalse(self.calls)
        with patch.object(llama, "request_json", side_effect=llama.Failure("timeout")) as request:
            self.assertEqual(self.read()["error"], "timeout")
            request.assert_called_once()
        self.configure("openai", "llama")
        for bad in [dict(status="incomplete"), dict(status="completed", model="quick-other"),
                    dict(status="completed", model="quick", output=[dict(type="function_call")])]:
            with patch.object(llama, "request_json", return_value=bad) as request:
                self.assertEqual(self.read()["state"], "failed")
                request.assert_called_once()

    def test_upgrade_preserves_existing_card_and_history(self):
        old = storage.Store(self.store.config.parent / "old-config", self.store.data.parent / "old-data")
        with patch.object(storage, "MIGRATIONS", storage.MIGRATIONS[:6]):
            old.start()
            job = retain(Processor(old), "old-event", self.text)
            with old.connection() as db:
                key = library.ensure(db, library.NewCard(observer="rook", subject="finch", kind="person"))
                library.bind(db, key, job)
                grant = library.sources(db)[0]["grant_id"]
                rid = db.execute("""INSERT INTO readings(card,grant_id,started,model,state,field,value)
                    VALUES(?,?,'2025-01-01','scripted','pending','preferred_name','Kit')""",
                    (key, grant)).lastrowid
                db.execute("UPDATE readings SET state='accepted' WHERE id=?", (rid,))
                db.execute("""INSERT INTO changes(card,field,value,author,created,reading)
                              VALUES(?,'preferred_name','Kit','owner','2025-01-02',?)""", (key, rid))
        old.start()
        verify(old)
        with old.connection() as db:
            self.assertIsNone(card_models.settings(db)["roles"])
            snapshot = library.snapshot(db)
            self.assertEqual(snapshot["runs"][0]["state"], "accepted")
            self.assertIsNone(snapshot["runs"][0]["route"])
            person = next(c for c in snapshot["cards"] if c["id"] == key)
            self.assertEqual(person["entries"]["preferred_name"]["value"], "Kit")
